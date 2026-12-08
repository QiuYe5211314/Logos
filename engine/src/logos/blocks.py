from __future__ import annotations

import re
from dataclasses import dataclass

from markdown_it import MarkdownIt

from .models import Block, BlockType
from .util import sha256_text

_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
_FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")


@dataclass(frozen=True)
class SegmentResult:
    blocks: list[Block]
    frontmatter_end: int
    warnings: list[str]


def _line_offsets(text: str) -> list[int]:
    offsets = [0]
    total = 0
    for line in text.splitlines(keepends=True):
        total += len(line)
        offsets.append(total)
    if offsets[-1] != len(text):
        offsets.append(len(text))
    return offsets


def split_frontmatter(source: str) -> tuple[str, str, int]:
    """Return (frontmatter, body, body_start_offset).

    A YAML frontmatter is only recognised when the very first line is `---`
    and a closing `---` or `...` follows. It is kept verbatim.
    """
    lines = source.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return "", source, 0
    for index in range(1, len(lines)):
        if lines[index].strip() in {"---", "..."}:
            end = sum(len(line) for line in lines[: index + 1])
            return source[:end], source[end:], end
    return "", source, 0


def _heading_text(markdown: str) -> str:
    first = markdown.splitlines()[0] if markdown.splitlines() else markdown
    match = _HEADING_RE.match(first.rstrip("\n"))
    return match.group(2).strip() if match else first.strip()


def _looks_like_math(text: str) -> bool:
    stripped = text.strip()
    if len(stripped) < 4:
        return False
    return (
        (stripped.startswith("$$") and stripped.endswith("$$"))
        or (stripped.startswith("\\[") and stripped.endswith("\\]"))
    )


def segment_markdown(source: str) -> SegmentResult:
    frontmatter, body, body_start = split_frontmatter(source)
    body_offsets = _line_offsets(body)
    warnings: list[str] = []
    blocks: list[Block] = []

    def add_block(
        block_type: BlockType,
        start: int,
        end: int,
        *,
        level: int | None = None,
        line_start: int | None = None,
        line_end: int | None = None,
    ) -> None:
        if end <= start:
            return
        text = source[start:end]
        if not text.strip():
            return
        blocks.append(
            Block(
                id="",
                index=len(blocks),
                type=block_type,
                start=start,
                end=end,
                text=text,
                hash=sha256_text(text),
                level=level,
                line_start=line_start,
                line_end=line_end,
            )
        )

    if frontmatter:
        add_block(BlockType.frontmatter, 0, body_start, line_start=0, line_end=body_start)

    md = MarkdownIt("commonmark").enable("table")
    tokens = md.parse(body)
    body_line_count = len(body.splitlines(keepends=True))

    for token in tokens:
        if token.level != 0 or token.map is None:
            continue
        start_line, end_line = token.map
        if start_line < 0 or end_line > body_line_count:
            warnings.append(f"token {token.type} has an invalid line map")
            continue
        start = body_start + body_offsets[start_line]
        end = body_start + body_offsets[end_line]
        if end <= start:
            continue

        if token.type == "heading_open":
            level = int(token.tag[1]) if token.tag.startswith("h") else None
            add_block(
                BlockType.heading,
                start,
                end,
                level=level,
                line_start=start_line,
                line_end=end_line,
            )
        elif token.type == "paragraph_open":
            text = source[start:end]
            add_block(
                BlockType.math if _looks_like_math(text) else BlockType.paragraph,
                start,
                end,
                line_start=start_line,
                line_end=end_line,
            )
        elif token.type in {"bullet_list_open", "ordered_list_open"}:
            add_block(BlockType.list, start, end, line_start=start_line, line_end=end_line)
        elif token.type == "blockquote_open":
            add_block(BlockType.blockquote, start, end, line_start=start_line, line_end=end_line)
        elif token.type == "table_open":
            add_block(BlockType.table, start, end, line_start=start_line, line_end=end_line)
        elif token.type in {"fence", "code_block"}:
            add_block(BlockType.code, start, end, line_start=start_line, line_end=end_line)
        elif token.type == "html_block":
            add_block(BlockType.html, start, end, line_start=start_line, line_end=end_line)
        elif token.type in {"math_block", "math_inline_double"}:
            add_block(BlockType.math, start, end, line_start=start_line, line_end=end_line)
        elif token.type == "hr":
            add_block(BlockType.other, start, end, line_start=start_line, line_end=end_line)

    # Nothing parsed: keep the whole source as one paragraph rather than losing it.
    if not blocks and source.strip():
        warnings.append("no Markdown block recognised; the source is kept as one block")
        add_block(BlockType.paragraph, 0, len(source), line_start=0, line_end=body_line_count)

    blocks.sort(key=lambda b: b.start)
    for index, block in enumerate(blocks):
        block.index = index
        block.id = f"B{index + 1:04d}"

    _check_coverage(source, blocks, warnings)
    return SegmentResult(blocks=blocks, frontmatter_end=body_start, warnings=warnings)


def _check_coverage(source: str, blocks: list[Block], warnings: list[str]) -> None:
    """Warn about non-whitespace characters that no block covers."""
    covered = bytearray(len(source))
    for block in blocks:
        covered[block.start : block.end] = b"\x01" * (block.end - block.start)
    gaps: list[tuple[int, int]] = []
    start: int | None = None
    for index, flag in enumerate(covered):
        if not flag and not source[index].isspace():
            if start is None:
                start = index
        elif start is not None:
            gaps.append((start, index))
            start = None
    if start is not None:
        gaps.append((start, len(source)))
    for start, end in gaps[:5]:
        snippet = source[start:end][:60].replace("\n", " ")
        warnings.append(f"uncovered source text at offset {start}: {snippet!r}")


def heading_text(block: Block) -> str:
    if block.type is not BlockType.heading:
        return block.text.strip()
    return _heading_text(block.text)
