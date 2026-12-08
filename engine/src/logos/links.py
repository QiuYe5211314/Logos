from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable

from .config import LinkSettings
from .models import Block, BlockType, LinkKind, LinkProposal, Note, NoteKind
from .util import is_word_char

_BLOCKED_BY_TYPE = {
    BlockType.frontmatter,
    BlockType.heading,
    BlockType.table,
    BlockType.code,
    BlockType.math,
    BlockType.html,
}
_LIST_PREFIX = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+")
_BLOCKQUOTE_PREFIX = re.compile(r"^(\s*>\s?)")
_FOOTNOTE_PREFIX = re.compile(r"^\s*\[\^[^\]]+\]:")
_BARE_URL = re.compile(r"https?://[^\s<>()]+")
_HTML_TAG = re.compile(r"<[^>\n]{1,200}>")
_HTML_ENTITY = re.compile(r"&[A-Za-z0-9#]{1,12};")
_WIKILINK = re.compile(r"\[\[[^\]\n]{1,300}\]\]")
_MD_LINK = re.compile(r"!?\[[^\]\n]{0,300}\]\([^)\n]{0,1000}\)")
_CANON = str.maketrans({"\u2019": "'", "\u2018": "'", "\u00a0": " ", "\u2009": " "})


def _zero(mask: bytearray, start: int, end: int) -> None:
    start = max(0, start)
    end = min(len(mask), end)
    if end > start:
        mask[start:end] = b"\x00" * (end - start)


def build_linkable_mask(text: str, block_type: BlockType) -> bytearray:
    mask = bytearray(b"\x01" * len(text))
    if block_type in _BLOCKED_BY_TYPE:
        return bytearray(len(text))

    # Block-level prefixes.
    cursor = 0
    for line in text.splitlines(keepends=True):
        if _FOOTNOTE_PREFIX.match(line):
            _zero(mask, cursor, cursor + len(line))
        else:
            for regex in (_BLOCKQUOTE_PREFIX, _LIST_PREFIX):
                match = regex.match(line)
                if match:
                    _zero(mask, cursor + match.start(1), cursor + match.end())
        if line.startswith("    ") and not _LIST_PREFIX.match(line):
            _zero(mask, cursor, cursor + len(line))
        cursor += len(line)

    # Inline constructs.
    for match in _WIKILINK.finditer(text):
        _zero(mask, match.start(), match.end())
    for match in _MD_LINK.finditer(text):
        _zero(mask, match.start(), match.end())
    for match in _BARE_URL.finditer(text):
        _zero(mask, match.start(), match.end())
    for match in _HTML_TAG.finditer(text):
        _zero(mask, match.start(), match.end())
    for match in _HTML_ENTITY.finditer(text):
        _zero(mask, match.start(), match.end())

    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        if ch == "\\" and i + 1 < length and text[i + 1] in "([":
            closer = "\\)" if text[i + 1] == "(" else "\\]"
            end = text.find(closer, i + 2)
            if end != -1:
                _zero(mask, i, end + 2)
                i = end + 2
                continue
        if ch == "\\" and i + 1 < length:
            _zero(mask, i, i + 2)
            i += 2
            continue
        if ch == "`":
            run = 1
            while i + run < length and text[i + run] == "`":
                run += 1
            end = text.find("`" * run, i + run)
            if end != -1:
                _zero(mask, i, end + run)
                i = end + run
                continue
            _zero(mask, i, i + run)
            i += run
            continue
        if ch == "$":
            run = 2 if text.startswith("$$", i) else 1
            end = _find_unescaped(text, "$" * run, i + run)
            if end != -1:
                _zero(mask, i, end + run)
                i = end + run
                continue
            i += run
            continue
        if ch == "\\" and i + 1 < length and text[i + 1] in "([":
            closer = "\\)" if text[i + 1] == "(" else "\\]"
            end = text.find(closer, i + 2)
            if end != -1:
                _zero(mask, i, end + 2)
                i = end + 2
                continue
        if ch == "%" and text.startswith("%%", i):
            end = text.find("%%", i + 2)
            if end != -1:
                _zero(mask, i, end + 2)
                i = end + 2
                continue
        if ch == "<":
            end = text.find(">", i + 1)
            if 0 < end - i <= 200:
                _zero(mask, i, end + 1)
                i = end + 1
                continue
        if ch in "*_~" or ch in "\r\n":
            _zero(mask, i, i + 1)
        i += 1

    return mask


def _find_unescaped(text: str, needle: str, start: int) -> int:
    index = start
    while True:
        index = text.find(needle, index)
        if index == -1:
            return -1
        backslashes = 0
        cursor = index - 1
        while cursor >= 0 and text[cursor] == "\\":
            backslashes += 1
            cursor -= 1
        if backslashes % 2 == 0:
            return index
        index += len(needle)


def _canonical(text: str) -> str:
    return text.translate(_CANON)


def _boundary_ok(text: str, start: int, end: int) -> bool:
    if start > 0 and is_word_char(text[start - 1]) and is_word_char(text[start]):
        return False
    return not (
        end < len(text) and is_word_char(text[end - 1]) and is_word_char(text[end])
    )


def resolve_anchor(block: Block, query: str, settings: LinkSettings) -> tuple[int, int, str] | None:
    query = query.strip()
    if not query:
        return None
    if len(query) < settings.min_anchor_chars or len(query) > settings.max_anchor_chars:
        return None
    if any(ch in query for ch in "|[]\n\r"):
        return None
    mask = build_linkable_mask(block.text, block.type)
    haystack = _canonical(block.text)
    needle = _canonical(query)
    for match in re.finditer(re.escape(needle), haystack, flags=re.IGNORECASE):
        start, end = match.span()
        if not all(mask[start:end]):
            continue
        if block.text[start:end].strip() != block.text[start:end]:
            continue
        if not _boundary_ok(block.text, start, end):
            continue
        return start, end, block.text[start:end]
    return None


def _normalize_term(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"[^\w]+", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


def _phrase_in(phrase: str, container: str) -> bool:
    if not phrase or not container:
        return False
    return f" {phrase} " in f" {container} "


def is_precise_anchor(
    anchor: str,
    *,
    target_title: str,
    target_aliases: Iterable[str],
    target_kind: NoteKind,
    link_kind: LinkKind,
    settings: LinkSettings,
    target_text: str | None = None,
) -> bool:
    normalized_anchor = _normalize_term(anchor)
    if not normalized_anchor:
        return False
    words = normalized_anchor.split()
    if len(words) == 1 and settings.is_generic(words[0]):
        return False
    if target_kind in {NoteKind.chapter}:
        return False
    if link_kind is LinkKind.related:
        if target_kind is NoteKind.chapter:
            return False
    elif target_kind not in {NoteKind.definition, NoteKind.theorem, NoteKind.method}:
        return False

    candidates = [_normalize_term(target_title), *(_normalize_term(a) for a in target_aliases)]
    for candidate in candidates:
        if not candidate:
            continue
        if _phrase_in(normalized_anchor, candidate) or _phrase_in(candidate, normalized_anchor):
            return True
    # A section note can be a broad container ("I Limiti") while the precise
    # concept ("teorema del confronto") lives in its body. For a related link,
    # accept a multi-word concept when it is actually present in the target.
    return bool(
        link_kind is LinkKind.related
        and target_kind is NoteKind.section
        and len(words) >= 2
        and target_text
        and _phrase_in(normalized_anchor, _normalize_term(target_text))
    )


def resolve_link_proposal(
    proposal: LinkProposal,
    block: Block,
    *,
    target_title: str,
    target_aliases: Iterable[str],
    target_kind: NoteKind,
    settings: LinkSettings,
    target_text: str | None = None,
) -> LinkProposal:
    if target_kind is NoteKind.section and proposal.kind is not LinkKind.related:
        # A broad section cannot be an essential definition/theorem target.
        # Keep the link as a related concept link instead of discarding it.
        proposal.kind = LinkKind.related
        proposal.priority = 3
        proposal.essential = False
    if not is_precise_anchor(
        proposal.query,
        target_title=target_title,
        target_aliases=target_aliases,
        target_kind=target_kind,
        link_kind=proposal.kind,
        settings=settings,
        target_text=target_text,
    ):
        proposal.status = "unresolved"
        return proposal
    resolved = resolve_anchor(block, proposal.query, settings)
    if resolved is None:
        proposal.status = "unresolved"
        return proposal
    start, end, exact = resolved
    proposal.start = start
    proposal.end = end
    proposal.anchor = exact
    return proposal


def select_links(
    proposals: Iterable[LinkProposal],
    blocks: dict[str, Block],
    targets: dict[str, Note],
    settings: LinkSettings,
) -> list[LinkProposal]:
    by_note: dict[str, list[LinkProposal]] = defaultdict(list)
    for proposal in proposals:
        if proposal.status == "unresolved" or proposal.start is None:
            continue
        target = targets.get(proposal.target_note)
        if target is None:
            proposal.status = "unresolved"
            continue
        if target.id == proposal.source_note:
            proposal.status = "rejected"
            continue
        if proposal.kind is LinkKind.related and not settings.allow_related:
            proposal.status = "rejected"
            continue
        if (
            proposal.kind is not LinkKind.related
            and target.kind not in {NoteKind.definition, NoteKind.theorem, NoteKind.method}
        ):
            proposal.status = "rejected"
            continue
        proposal.target_link = target.link_name
        by_note[proposal.source_note].append(proposal)

    selected: list[LinkProposal] = []
    for note_proposals in by_note.values():
        # One link per destination, at its earliest eligible occurrence.
        best: dict[str, tuple[tuple[int, int], LinkProposal]] = {}
        for proposal in note_proposals:
            block = blocks.get(proposal.block_id)
            if block is None:
                proposal.status = "unresolved"
                continue
            position = (block.index, proposal.start or 0)
            current = best.get(proposal.target_note)
            if current is None or position < current[0]:
                best[proposal.target_note] = (position, proposal)

        ordered = sorted(
            best.values(),
            key=lambda item: (item[1].priority, item[1].essential is False, item[0]),
        )
        block_counts: dict[str, int] = defaultdict(int)
        note_count = 0
        for _, proposal in ordered:
            if note_count >= settings.max_per_note:
                proposal.status = "rejected"
                continue
            if block_counts[proposal.block_id] >= settings.max_per_block:
                proposal.status = "rejected"
                continue
            proposal.status = "selected"
            block_counts[proposal.block_id] += 1
            note_count += 1
            selected.append(proposal)
    return selected


def apply_links(
    body: str,
    *,
    body_start: int,
    blocks: dict[str, Block],
    links: Iterable[LinkProposal],
) -> str:
    edits: list[tuple[int, int, str]] = []
    for link in links:
        if link.status != "selected" or link.start is None or link.end is None:
            continue
        block = blocks.get(link.block_id)
        if block is None:
            continue
        start = block.start - body_start + link.start
        end = block.start - body_start + link.end
        if body[start:end] != link.anchor:
            continue
        target = link.target_link or link.target_note
        edits.append((start, end, f"[[{target}|{link.anchor}]]"))
    edits.sort(key=lambda item: (item[0], item[1]))
    output: list[str] = []
    cursor = 0
    for start, end, replacement in edits:
        if start < cursor:
            continue
        output.append(body[cursor:start])
        output.append(replacement)
        cursor = end
    output.append(body[cursor:])
    return "".join(output)
