from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from .config import OrganizeSettings
from .models import Block, BlockType, Chapter, Note, NoteKind, Plan
from .util import clean_display, sanitize_filename, word_tokens

_NUMBERING = re.compile(r"^\s*\d+(?:\.\d+)*[.)]?\s*")
_SECTION_LEVEL = re.compile(r"^\s*\d+\.\d+")
_TOC_TITLE = re.compile(r"\b(indice|sommario|table of contents|contents)\b", re.IGNORECASE)
_KIND_PATTERNS: list[tuple[re.Pattern[str], NoteKind]] = [
    (re.compile(r"\bdefinizione|definizioni\b", re.IGNORECASE), NoteKind.definition),
    (
        re.compile(r"\bteorema|teoremi|lemma|lemmi|corollario|corollari|criterio\b", re.IGNORECASE),
        NoteKind.theorem,
    ),
    (re.compile(r"\bmetodo|metodi|procedimento|algoritmo|tecnica\b", re.IGNORECASE), NoteKind.method),
    (re.compile(r"\besempio|esempi\b", re.IGNORECASE), NoteKind.example),
    (re.compile(r"\bdimostrazione|dimostrazioni\b", re.IGNORECASE), NoteKind.proof),
    (re.compile(r"\bosservazione|osservazioni|nota|avvertenza\b", re.IGNORECASE), NoteKind.remark),
]


class PlanError(ValueError):
    pass


def infer_note_kind(title: str) -> NoteKind:
    for pattern, kind in _KIND_PATTERNS:
        if pattern.search(title):
            return kind
    return NoteKind.section


def clean_title(title: str) -> str:
    title = _NUMBERING.sub("", title.strip())
    title = clean_display(title, fallback="Senza titolo")
    return title


def _heading_title(block: Block) -> str:
    text = block.text.splitlines()[0] if block.text.splitlines() else block.text
    text = re.sub(r"^#{1,6}[ \t]+", "", text)
    text = re.sub(r"[ \t]*#+[ \t]*$", "", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    return clean_display(text, fallback="Senza titolo")


def _unique_folder(title: str, used: set[str]) -> str:
    base = sanitize_filename(title, fallback="Capitolo")
    candidate = base
    index = 2
    while candidate.casefold() in used:
        candidate = f"{base} ({index})"
        index += 1
    used.add(candidate.casefold())
    return candidate


def _unique_filename(title: str, chapter: str, used: set[tuple[str, str]]) -> str:
    base = sanitize_filename(title, fallback="Nota")
    candidate = base
    index = 2
    while (chapter.casefold(), candidate.casefold()) in used:
        candidate = f"{base} ({index})"
        index += 1
    used.add((chapter.casefold(), candidate.casefold()))
    return f"{candidate}.md"


def _note_words(blocks: Iterable[Block]) -> int:
    return sum(len(word_tokens(block.text)) for block in blocks)


def _make_note(
    *,
    title: str,
    chapter_folder: str,
    block_slice: list[Block],
    used_paths: set[tuple[str, str]],
    note_id: str,
    generated_title: bool = False,
    part: int | None = None,
) -> Note:
    cleaned = clean_title(title)
    display_title = f"{cleaned} ({part})" if part else cleaned
    filename = _unique_filename(display_title, chapter_folder, used_paths)
    path = f"{chapter_folder}/{filename}" if chapter_folder else filename
    aliases = list(dict.fromkeys([display_title, cleaned]))
    return Note(
        id=note_id,
        title=display_title,
        path=path,
        chapter=chapter_folder,
        kind=infer_note_kind(cleaned),
        aliases=aliases,
        start_block=block_slice[0].id,
        end_block=block_slice[-1].id,
        block_ids=[block.id for block in block_slice],
        part=part,
        generated_title=generated_title,
    )


def _split_blocks(
    blocks: list[Block],
    *,
    max_words: int,
    max_blocks: int,
) -> list[list[Block]]:
    if not blocks:
        return []
    total_words = _note_words(blocks)
    if total_words <= max_words and len(blocks) <= max_blocks:
        return [blocks]

    chunks: list[list[Block]] = []
    current: list[Block] = []
    current_words = 0
    for block in blocks:
        words = len(word_tokens(block.text))
        over_words = current and current_words + words > max_words
        over_blocks = current and len(current) + 1 > max_blocks
        boundary = block.type in {BlockType.heading, BlockType.paragraph, BlockType.list, BlockType.blockquote}
        if (over_words or over_blocks) and boundary:
            chunks.append(current)
            current = []
            current_words = 0
        current.append(block)
        current_words += words
    if current:
        chunks.append(current)
    if len(chunks) <= 1:
        return [blocks]
    return chunks


def _chapters_from_headings(headings: list[Block]) -> tuple[int, int, list[Block]]:
    if not headings:
        return 0, 0, []
    levels = sorted({int(b.level) for b in headings if b.level is not None})
    counts = Counter(int(b.level) for b in headings if b.level is not None)
    minimum = levels[0]
    if minimum == 1 and counts[minimum] == 1 and len(levels) > 1:
        rest = [level for level in levels if level > minimum]
        chapter_level = rest[0] if rest else minimum
        note_level = rest[1] if len(rest) > 1 else chapter_level
    else:
        chapter_level = minimum
        note_level = levels[1] if len(levels) > 1 else chapter_level
    return chapter_level, note_level, headings


def _structural_headings(blocks: list[Block]) -> tuple[list[Block], set[int], list[str]]:
    """Return headings used for structure, pages that look like a TOC, warnings.

    A table of contents is a page with many headings and almost no prose. Its
    lines are text and must be preserved, but they are navigation, not a second
    copy of the document structure.
    """
    by_page: dict[int, list[Block]] = {}
    for block in blocks:
        if block.page is not None:
            by_page.setdefault(block.page, []).append(block)
    toc_pages: set[int] = set()
    warnings: list[str] = []
    for page, page_blocks in by_page.items():
        headings = [block for block in page_blocks if block.type is BlockType.heading]
        prose_words = sum(
            len(word_tokens(block.text))
            for block in page_blocks
            if block.type is not BlockType.heading
        )
        if (len(headings) >= 5 and prose_words < 80) or (len(headings) >= 3 and any(
            _TOC_TITLE.search(block.text) for block in headings
        )):
            toc_pages.add(page)
    headings = [
        block
        for block in blocks
        if block.type is BlockType.heading and block.page not in toc_pages
    ]
    if toc_pages:
        warnings.append(
            "indice rilevato nelle pagine "
            + ", ".join(str(page) for page in sorted(toc_pages))
            + "; le sue righe non sono usate come struttura"
        )
    return headings, toc_pages, warnings


def build_schema_plan(
    *,
    source: str,
    blocks: list[Block],
    subject: str,
    settings: OrganizeSettings | None = None,
) -> Plan:
    settings = settings or OrganizeSettings()
    if not blocks:
        raise PlanError("document has no blocks")
    structural, toc_pages, toc_warnings = _structural_headings(blocks)
    chapter_level, note_level, headings = _chapters_from_headings(structural)
    warnings: list[str] = list(toc_warnings)
    # A section number written at chapter level (e.g. the transcriber emitted
    # "## 8.7 ..." inside chapter 8) is still a section, not a new chapter.
    if note_level > chapter_level:
        for heading in headings:
            if heading.level == chapter_level and _SECTION_LEVEL.match(_heading_title(heading)):
                heading.level = note_level
    notes: list[Note] = []
    chapters: list[Chapter] = []
    used_paths: set[tuple[str, str]] = set()
    used_folders: set[str] = set()
    note_counter = 0

    def next_id() -> str:
        nonlocal note_counter
        note_counter += 1
        return f"N{note_counter:04d}"

    if not headings:
        chunks = _split_blocks(
            blocks,
            max_words=settings.max_note_words,
            max_blocks=settings.max_note_blocks,
        )
        for index, chunk in enumerate(chunks, start=1):
            part = index if len(chunks) > 1 else None
            notes.append(
                _make_note(
                    title=subject or "Documento",
                    chapter_folder="",
                    block_slice=chunk,
                    used_paths=used_paths,
                    note_id=next_id(),
                    generated_title=True,
                    part=part,
                )
            )
    else:
        chapter_headings = [b for b in headings if b.level == chapter_level]
        first_chapter_index = chapter_headings[0].index if chapter_headings else 0
        # Everything before the first chapter heading (frontmatter, document title,
        # introduction) is kept in a root-level introduction note. If it is only
        # YAML frontmatter, it is folded into the first chapter instead.
        pre_chapter = blocks[:first_chapter_index]
        pre_meaningful = any(b.type is not BlockType.frontmatter for b in pre_chapter)
        if pre_meaningful:
            notes.append(
                _make_note(
                    title="Indice del documento" if toc_pages else "Introduzione",
                    chapter_folder="",
                    block_slice=pre_chapter,
                    used_paths=used_paths,
                    note_id=next_id(),
                    generated_title=True,
                )
            )
            prefix_only_frontmatter = False
        else:
            prefix_only_frontmatter = bool(pre_chapter)

        chapter_slices = []
        for i, heading in enumerate(chapter_headings):
            end = chapter_headings[i + 1].index if i + 1 < len(chapter_headings) else len(blocks)
            chapter_slices.append((heading, heading.index, end))
        if not chapter_slices:
            chapter_slices = [(headings[0], 0, len(blocks))]
        if prefix_only_frontmatter and chapter_slices:
            heading, _start, end = chapter_slices[0]
            chapter_slices[0] = (heading, 0, end)

        for chapter_heading, chapter_start, chapter_end in chapter_slices:
            chapter_title = _heading_title(chapter_heading) if chapter_heading else subject
            folder = _unique_folder(chapter_title, used_folders)
            chapters.append(Chapter(title=chapter_title, folder=folder))
            chapter_blocks = blocks[chapter_start:chapter_end]

            if chapter_level == note_level:
                note_groups = [(chapter_title, chapter_blocks)]
            else:
                anchors = [
                    b
                    for b in chapter_blocks
                    if b.type is BlockType.heading and b.level == note_level
                ]
                note_groups = []
                if anchors:
                    for i, anchor in enumerate(anchors):
                        start = chapter_start if i == 0 else anchor.index
                        end = anchors[i + 1].index if i + 1 < len(anchors) else chapter_end
                        note_groups.append((_heading_title(anchor), blocks[start:end]))
                else:
                    note_groups = [(chapter_title, chapter_blocks)]

            for _group_index, (title, group_blocks) in enumerate(note_groups, start=1):
                if not group_blocks:
                    continue
                chunks = _split_blocks(
                    group_blocks,
                    max_words=settings.max_note_words,
                    max_blocks=settings.max_note_blocks,
                )
                for part_index, chunk in enumerate(chunks, start=1):
                    part = part_index if len(chunks) > 1 else None
                    notes.append(
                        _make_note(
                            title=title,
                            chapter_folder=folder,
                            block_slice=chunk,
                            used_paths=used_paths,
                            note_id=next_id(),
                            generated_title=False,
                            part=part,
                        )
                    )

    plan = Plan(mode="schema", chapters=chapters, notes=notes, warnings=warnings)
    errors = validate_plan(plan, blocks)
    if errors:
        raise PlanError("; ".join(errors))
    return plan


def validate_plan(plan: Plan, blocks: list[Block]) -> list[str]:
    errors: list[str] = []
    block_by_id = {block.id: block for block in blocks}
    seen: list[str] = []
    paths: set[str] = set()
    for note in plan.notes:
        if not note.block_ids:
            errors.append(f"note {note.id} has no blocks")
            continue
        if note.path.casefold() in paths:
            errors.append(f"duplicate note path: {note.path}")
        paths.add(note.path.casefold())
        if note.start_block != note.block_ids[0] or note.end_block != note.block_ids[-1]:
            errors.append(f"note {note.id} start/end do not match its blocks")
        previous_index: int | None = None
        for block_id in note.block_ids:
            block = block_by_id.get(block_id)
            if block is None:
                errors.append(f"note {note.id} references unknown block {block_id}")
                continue
            if previous_index is not None and block.index != previous_index + 1:
                errors.append(f"note {note.id} is not contiguous around {block_id}")
            previous_index = block.index
            seen.append(block_id)
    expected = [block.id for block in blocks]
    if seen != expected:
        missing = [block_id for block_id in expected if block_id not in seen]
        duplicated = [block_id for block_id, count in Counter(seen).items() if count > 1]
        if missing:
            errors.append(f"blocks not assigned: {missing[:8]}")
        if duplicated:
            errors.append(f"blocks assigned more than once: {duplicated[:8]}")
        if not missing and not duplicated:
            errors.append("blocks are not in source order across notes")
    return errors


def plan_note_map(plan: Plan) -> dict[str, Note]:
    return {note.id: note for note in plan.notes}


def normalize_plan_kinds(plan: Plan) -> Plan:
    """Fill missing/auto-plan kinds from the note title.

    An automatic plan often labels every note "section"; without types, all
    definition/theorem links are rejected. The title is a safe local signal.
    """
    for note in plan.notes:
        if note.kind is NoteKind.section:
            inferred = infer_note_kind(note.title)
            if inferred is not NoteKind.section:
                note.kind = inferred
    return plan


def note_body(source: str, note: Note, blocks: dict[str, Block]) -> tuple[str, int]:
    first = blocks[note.start_block]
    last = blocks[note.end_block]
    return source[first.start : last.end], first.start


def iter_note_bodies(source: str, plan: Plan, blocks: dict[str, Block]):
    for note in plan.notes:
        body, start = note_body(source, note, blocks)
        yield note, body, start


def assert_paths_inside(plan: Plan, root: Path) -> None:
    for note in plan.notes:
        candidate = (root / note.path).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError as exc:
            raise PlanError(f"note path escapes vault: {note.path}") from exc
