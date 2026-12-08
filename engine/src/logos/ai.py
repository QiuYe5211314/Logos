from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any, Literal

from .config import AppConfig
from .events import EventWriter
from .links import resolve_link_proposal, select_links
from .models import (
    Block,
    Chapter,
    LinkKind,
    LinkProposal,
    Note,
    NoteKind,
    Plan,
)
from .organize import (
    PlanError,
    _make_note,
    _unique_folder,
    normalize_plan_kinds,
    validate_plan,
)
from .prompts import LINKS_SYSTEM, ORGANIZE_SYSTEM, links_user, organize_user
from .providers.base import LLMResponse, Provider
from .providers.openai_compat import parse_json_response


def _blocks_prompt(blocks: Iterable[Block], *, max_block_chars: int = 2500) -> str:
    lines: list[str] = []
    for block in blocks:
        text = block.text.strip()
        if len(text) > max_block_chars:
            text = text[:max_block_chars] + " …"
        kind = f" heading level {block.level}" if block.type.value == "heading" else f" {block.type.value}"
        lines.append(f"[{block.id}]{kind}: {text}")
    return "\n\n".join(lines)


def _chunk_note_blocks(blocks: list[Block], max_blocks: int) -> list[list[Block]]:
    """Keep each link request small enough for a reliable JSON answer.

    A 120-block note in one prompt is both slow and prone to truncated JSON;
    splitting at block boundaries preserves block ids and lets the engine merge
    the proposals afterwards.
    """
    limit = max(5, max_blocks)
    char_limit = 24_000
    chunks: list[list[Block]] = []
    current: list[Block] = []
    current_chars = 0
    for block in blocks:
        size = len(block.text)
        if current and (len(current) >= limit or current_chars + size > char_limit):
            chunks.append(current)
            current = []
            current_chars = 0
        current.append(block)
        current_chars += size
    if current:
        chunks.append(current)
    return chunks or [blocks]


def _target_text(target: Note, blocks: dict[str, Block]) -> str:
    return "\n".join(
        blocks[block_id].text
        for block_id in target.block_ids
        if block_id in blocks
    )


def _catalogue(notes: Iterable[Note], extra: dict[str, Note] | None = None) -> str:
    lines: list[str] = []
    for note in notes:
        aliases = ", ".join(note.aliases)
        lines.append(f"- {note.id} | {note.title} | kind={note.kind.value} | aliases={aliases}")
    for note in (extra or {}).values():
        aliases = ", ".join(note.aliases)
        lines.append(f"- {note.id} | {note.title} | kind={note.kind.value} | aliases={aliases} | existing")
    return "\n".join(lines)


def _parse_plan_json(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, dict) or not isinstance(data.get("chapters"), list):
        raise PlanError("AI plan must contain a chapters array")
    result: list[dict[str, Any]] = []
    for chapter in data["chapters"]:
        if not isinstance(chapter, dict) or not isinstance(chapter.get("notes"), list):
            raise PlanError("each chapter must contain a notes array")
        for note in chapter["notes"]:
            if not isinstance(note, dict):
                raise PlanError("each note must be an object")
            for key in ("start", "end", "title"):
                if not isinstance(note.get(key), str) or not note[key].strip():
                    raise PlanError(f"note is missing {key}")
            result.append({**note, "chapter": str(chapter.get("title") or "Capitolo")})
    return result


def plan_auto(
    *,
    provider: Provider,
    config: AppConfig,
    blocks: list[Block],
    subject: str,
    events: EventWriter,
    text_model: str | None = None,
) -> tuple[Plan, list[LLMResponse]]:
    prompt = organize_user(
        subject=subject,
        blocks_text=_blocks_prompt(blocks),
        max_note_words=config.organize.max_note_words,
    )
    responses: list[LLMResponse] = []
    errors: list[str] = []
    data: Any = None
    for _attempt in range(2):
        user = prompt
        if errors:
            user += "\n\nYour previous answer was invalid:\n" + "\n".join(errors[:6])
            user += "\nReturn a corrected JSON object with a contiguous, complete partition."
        response = provider.complete(
            model=text_model or config.provider.text_model,
            system=ORGANIZE_SYSTEM,
            user=user,
            json_mode=config.provider.json_mode,
            max_tokens=32768,
            temperature=0.0,
        )
        responses.append(response)
        if not response.text.strip():
            errors = ["risposta vuota dal provider: probabile thinking o output troncato"]
            continue
        try:
            data = parse_json_response(response.text)
            raw_notes = _parse_plan_json(data)
            plan = _build_plan_from_ai(
                blocks=blocks,
                subject=subject,
                raw_notes=raw_notes,
                mode="auto",
            )
            errors = validate_plan(plan, blocks)
            if not errors:
                return plan, responses
        except (PlanError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            errors = [str(exc)]
    raise PlanError("AI plan invalid after one repair: " + "; ".join(errors[:8]))


def _build_plan_from_ai(
    *,
    blocks: list[Block],
    subject: str,
    raw_notes: list[dict[str, Any]],
    mode: Literal["schema", "auto"] = "auto",
) -> Plan:
    block_by_id = {block.id: block for block in blocks}
    block_index = {block.id: block.index for block in blocks}
    notes: list[Note] = []
    chapters: list[Chapter] = []
    used_paths: set[tuple[str, str]] = set()
    used_folders: set[str] = set()
    chapter_folders: dict[str, str] = {}
    note_counter = 0

    for note_counter, raw in enumerate(raw_notes, start=1):
        start = str(raw["start"])
        end = str(raw["end"])
        if start not in block_by_id or end not in block_by_id:
            raise PlanError(f"unknown block boundary {start}..{end}")
        if block_index[start] > block_index[end]:
            raise PlanError(f"reversed block boundary {start}..{end}")
        chapter_title = str(raw.get("chapter") or "Capitolo")
        if chapter_title not in chapter_folders:
            folder = _unique_folder(chapter_title, used_folders)
            chapter_folders[chapter_title] = folder
            chapters.append(Chapter(title=chapter_title, folder=folder))
        folder = chapter_folders[chapter_title]
        block_slice = blocks[block_index[start] : block_index[end] + 1]
        title = str(raw["title"])
        note = _make_note(
            title=title,
            chapter_folder=folder,
            block_slice=block_slice,
            used_paths=used_paths,
            note_id=f"N{note_counter:04d}",
            generated_title=True,
        )
        kind_value = raw.get("kind")
        if kind_value in {item.value for item in NoteKind}:
            note.kind = NoteKind(kind_value)
        notes.append(note)

    plan = Plan(mode=mode, chapters=chapters, notes=notes)
    normalize_plan_kinds(plan)
    errors = validate_plan(plan, blocks)
    if errors:
        raise PlanError("; ".join(errors))
    return plan


def generate_links(
    *,
    provider: Provider,
    config: AppConfig,
    plan: Plan,
    blocks: dict[str, Block],
    source: str,
    events: EventWriter,
    existing: dict[str, Note] | None = None,
    text_model: str | None = None,
) -> tuple[list[LinkProposal], list[LLMResponse]]:
    all_notes = {note.id: note for note in plan.notes}
    targets = {**all_notes, **(existing or {})}
    catalogue = _catalogue(plan.notes, existing)
    proposals: list[LinkProposal] = []
    responses: list[LLMResponse] = []
    counter = 0

    for note in plan.notes:
        note_blocks = [blocks[block_id] for block_id in note.block_ids]
        if not note_blocks:
            continue
        chunks = _chunk_note_blocks(note_blocks, config.links.max_blocks_per_call)
        for chunk_index, chunk in enumerate(chunks, start=1):
            text_parts: list[str] = []
            for block in chunk:
                text_parts.append(f"[{block.id}]\n{block.text.strip()}")
            note_text = "\n\n".join(text_parts)
            if not note_text.strip():
                continue
            events.emit(
                "progress",
                phase="links",
                label=f"{note.title[:48]} · parte {chunk_index}/{len(chunks)}",
                done=chunk_index,
                total=len(chunks),
            )
            raw_links: list[Any] = []
            for attempt in range(2):
                user = links_user(
                    note_title=note.title,
                    note_text=note_text,
                    catalogue=catalogue,
                    max_proposals=config.links.max_proposals_per_note,
                    generic_terms=config.links.generic_terms,
                )
                if attempt == 1:
                    user += (
                        "\n\nATTENZIONE: la risposta precedente non era JSON valido. "
                        "Restituisci esclusivamente l'oggetto {\"links\": [...]}, senza testo fuori dal JSON."
                    )
                response = provider.complete(
                    model=text_model or config.provider.text_model,
                    system=LINKS_SYSTEM.replace(
                        "{max_proposals}", str(config.links.max_proposals_per_note)
                    ),
                    user=user,
                    json_mode=config.provider.json_mode,
                    max_tokens=8192,
                    temperature=0.0,
                )
                responses.append(response)
                try:
                    data = parse_json_response(response.text)
                except (json.JSONDecodeError, ValueError):
                    if attempt == 0:
                        events.warning(
                            "W_LINKS_JSON_RETRY",
                            f"note {note.id} parte {chunk_index}: JSON invalido, riprovo",
                        )
                        continue
                    events.warning(
                        "W_LINKS_JSON",
                        f"note {note.id} parte {chunk_index}: JSON invalido dopo il retry",
                    )
                    break
                candidate = data.get("links") if isinstance(data, dict) else None
                if isinstance(candidate, list):
                    raw_links = candidate
                break

            for raw in raw_links:
                if not isinstance(raw, dict):
                    continue
                target_id = str(raw.get("target") or "")
                target = targets.get(target_id)
                if target is None or target.id == note.id:
                    continue
                if str(raw.get("block") or "") not in {block.id for block in chunk}:
                    continue
                try:
                    kind = LinkKind(str(raw.get("kind") or "related"))
                except ValueError:
                    kind = LinkKind.related
                kind_priority = {
                    LinkKind.definition: 0,
                    LinkKind.theorem_used: 1,
                    LinkKind.prerequisite: 2,
                    LinkKind.related: 3,
                }
                priority = kind_priority[kind]
                counter += 1
                proposal = LinkProposal(
                    id=f"L{counter:05d}",
                    source_note=note.id,
                    block_id=str(raw.get("block") or ""),
                    query=str(raw.get("anchor") or ""),
                    anchor="",
                    target_note=target_id,
                    kind=kind,
                    priority=max(0, min(3, priority)),
                    essential=kind in {LinkKind.definition, LinkKind.theorem_used, LinkKind.prerequisite},
                    reason=str(raw.get("reason") or ""),
                )
                link_block = blocks.get(proposal.block_id)
                if link_block is None:
                    proposal.status = "unresolved"
                    proposals.append(proposal)
                    continue
                proposal = resolve_link_proposal(
                    proposal,
                    link_block,
                    target_title=target.title,
                    target_aliases=target.aliases,
                    target_kind=target.kind,
                    target_text=_target_text(target, blocks),
                    settings=config.links,
                )
                proposals.append(proposal)

    selected = select_links(proposals, blocks, targets, config.links)
    plan.links = proposals
    for proposal in proposals:
        if proposal not in selected and proposal.status == "proposed":
            proposal.status = "rejected"
    unresolved = [proposal for proposal in proposals if proposal.status == "unresolved"]
    if unresolved:
        events.warning(
            "W_LINK_UNRESOLVED",
            f"{len(unresolved)} anchor proposti non trovati o non precisi; restano nel piano come scartati",
        )
    return proposals, responses
