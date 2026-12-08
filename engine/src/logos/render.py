from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml

from .links import apply_links
from .models import Block, CheckResult, Job, LinkProposal, Plan, VerificationReport
from .organize import PlanError, validate_plan
from .util import atomic_write_text

GENERATED_START = "<!-- logos:generated:start -->"
GENERATED_END = "<!-- logos:generated:end -->"


@dataclass(frozen=True)
class RenderedNote:
    path: str
    content: str
    body: str
    has_generated_frontmatter: bool
    note_id: str


def _frontmatter(job: Job, note_title: str, *, kind: str, block_count: int, aliases: list[str]) -> str:
    data = {
        "title": note_title,
        "aliases": aliases,
        "logos_source": Path(job.source_path).name,
        "logos_job": job.id,
        "logos_kind": kind,
        "logos_blocks": block_count,
    }
    yaml_text = yaml.safe_dump(
        data,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=1000,
    ).strip()
    return f"---\n{yaml_text}\n---\n\n"


def _note_body(
    source: str,
    note_id: str,
    plan: Plan,
    blocks: dict[str, Block],
    links: Iterable[LinkProposal],
) -> tuple[str, int]:
    note = next((n for n in plan.notes if n.id == note_id), None)
    if note is None:
        raise KeyError(f"unknown note {note_id}")
    first = blocks[note.start_block]
    last = blocks[note.end_block]
    body_start = first.start
    body = source[body_start:last.end]
    body = apply_links(body, body_start=body_start, blocks=blocks, links=links)
    if not body.endswith("\n"):
        body += "\n"
    return body, body_start


def render_note(
    *,
    source: str,
    plan: Plan,
    blocks: dict[str, Block],
    links: Iterable[LinkProposal],
    job: Job,
    note_id: str,
) -> RenderedNote:
    note = next((n for n in plan.notes if n.id == note_id), None)
    if note is None:
        raise KeyError(f"unknown note {note_id}")
    body, _body_start = _note_body(source, note_id, plan, blocks, links)
    first_block = blocks[note.start_block]
    has_original_frontmatter = first_block.type.value == "frontmatter" and body.startswith("---")
    if has_original_frontmatter:
        content = body
    else:
        content = (
            _frontmatter(
                job,
                note.title,
                kind=note.kind.value,
                block_count=len(note.block_ids),
                aliases=note.aliases,
            )
            + body
        )
    return RenderedNote(
        path=note.path,
        content=content,
        body=body,
        has_generated_frontmatter=not has_original_frontmatter,
        note_id=note.id,
    )


def render_plan(
    *,
    source: str,
    plan: Plan,
    blocks: dict[str, Block],
    links: Iterable[LinkProposal],
    job: Job,
) -> list[RenderedNote]:
    return [
        render_note(
            source=source,
            plan=plan,
            blocks=blocks,
            links=links,
            job=job,
            note_id=note.id,
        )
        for note in plan.notes
    ]


def index_path(subject: str) -> str:
    from .util import sanitize_filename

    name = sanitize_filename(subject, fallback="Indice")
    return f"_Indice {name}.md" if name != "Indice" else "_Indice.md"


def render_index(*, plan: Plan, job: Job) -> RenderedNote:
    path = index_path(job.subject)
    title = f"Indice — {job.subject}" if job.subject else "Indice"
    data = {
        "title": title,
        "logos_source": Path(job.source_path).name,
        "logos_job": job.id,
        "logos_generated": True,
    }
    yaml_text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000).strip()
    lines = [
        f"---\n{yaml_text}\n---\n",
        f"# {title}\n",
        "",
        f"Documento: `{Path(job.source_path).name}`  ",
        f"Modalità: **{plan.mode}**  ",
        f"Note: **{len(plan.notes)}**  ",
        f"Link selezionati: **{sum(1 for link in plan.links if link.status == 'selected')}**",
        "",
    ]
    chapters: dict[str, list] = {}
    for note in plan.notes:
        chapters.setdefault(note.chapter, []).append(note)
    for chapter, chapter_notes in chapters.items():
        heading = chapter or "Senza capitolo"
        lines.append(f"## {heading}")
        lines.append("")
        for note in chapter_notes:
            lines.append(f"- [[{note.link_name}|{note.title}]]")
        lines.append("")
    body = "\n".join(lines).rstrip() + "\n"
    return RenderedNote(
        path=path,
        content=body,
        body=body,
        has_generated_frontmatter=True,
        note_id="INDEX",
    )


def strip_frontmatter(text: str) -> str:
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---\n", 4)
    if end == -1:
        return text
    return text[end + 5 :]


def strip_generated_sections(text: str) -> str:
    while GENERATED_START in text and GENERATED_END in text:
        start = text.find(GENERATED_START)
        end = text.find(GENERATED_END, start)
        if end == -1:
            break
        end += len(GENERATED_END)
        if end < len(text) and text[end] == "\n":
            end += 1
        text = text[:start] + text[end:]
    return text


def note_body_from_content(rendered: RenderedNote) -> str:
    content = strip_generated_sections(rendered.content)
    if rendered.has_generated_frontmatter:
        content = strip_frontmatter(content)
    return content


def verify_rendered(
    *,
    source: str,
    plan: Plan,
    blocks: dict[str, Block],
    links: list[LinkProposal],
    rendered: list[RenderedNote],
) -> VerificationReport:
    report = VerificationReport()
    ordered_blocks = sorted(blocks.values(), key=lambda block: block.index)
    errors = validate_plan(plan, ordered_blocks)
    report.checks.append(
        CheckResult(
            name="partition",
            ok=not errors,
            detail="; ".join(errors) if errors else "all blocks assigned exactly once",
        )
    )
    report.errors.extend(errors)

    rendered_by_id = {item.note_id: item for item in rendered}
    for note in plan.notes:
        item = rendered_by_id.get(note.id)
        if item is None:
            report.errors.append(f"missing rendered note {note.id}")
            continue
        first = blocks[note.start_block]
        last = blocks[note.end_block]
        expected_body = source[first.start : last.end]
        if not expected_body.endswith("\n"):
            expected_body += "\n"
        if item.body != apply_links(
            expected_body,
            body_start=first.start,
            blocks=blocks,
            links=links,
        ):
            report.errors.append(f"note {note.id} body differs from source + selected links")

    for link in links:
        if link.status != "selected":
            continue
        block = blocks.get(link.block_id)
        if block is None or link.start is None or link.end is None:
            report.errors.append(f"selected link {link.id} has no resolved span")
            continue
        if block.text[link.start : link.end] != link.anchor:
            report.errors.append(f"link {link.id} does not wrap its exact anchor")
        if link.source_note not in rendered_by_id:
            report.errors.append(f"link {link.id} comes from an unknown note")

    report.checks.append(
        CheckResult(
            name="links",
            ok=not any("link" in error for error in report.errors),
            detail="all selected links wrap exact source text",
        )
    )
    report.checks.append(
        CheckResult(
            name="text",
            ok=not any("body differs" in error for error in report.errors),
            detail="rendered bodies match source slices plus link wrapping",
        )
    )
    report.ok = not report.errors
    return report


def write_rendered(root: Path, rendered: Iterable[RenderedNote]) -> list[Path]:
    written: list[Path] = []
    for item in rendered:
        target = (root / item.path).resolve()
        try:
            target.relative_to(root.resolve())
        except ValueError as exc:
            raise PlanError(f"rendered path escapes target: {item.path}") from exc
        atomic_write_text(target, item.content)
        written.append(target)
    return written
