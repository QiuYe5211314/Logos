from __future__ import annotations

from pathlib import Path

import pytest

from logos.blocks import segment_markdown
from logos.config import LinkSettings
from logos.links import resolve_link_proposal, select_links
from logos.models import Job, LinkKind, LinkProposal
from logos.organize import build_schema_plan
from logos.render import render_index, render_plan, verify_rendered


def _build(tmp_path: Path):
    source = """# Analisi

## Derivate

### Teorema di Rolle

Sia $f$ continua su $[a,b]$ e derivabile in $(a,b)$ con $f(a)=f(b)$.

### Applicazione

Per il teorema di Rolle esiste un punto con tangente orizzontale.
"""
    path = tmp_path / "analisi.md"
    path.write_text(source, encoding="utf-8")
    blocks_list = segment_markdown(source).blocks
    blocks = {block.id: block for block in blocks_list}
    plan = build_schema_plan(source=source, blocks=blocks_list, subject="Analisi")
    job = Job(
        id="JOB1",
        source_path=str(path),
        source_format="markdown",
        source_hash="hash",
        vault=str(tmp_path / "vault"),
        subject="Analisi",
    )
    source_note = next(note for note in plan.notes if note.title == "Applicazione")
    target = next(note for note in plan.notes if note.title == "Teorema di Rolle")
    block = next(
        block
        for block in blocks_list
        if "Per il teorema di Rolle" in block.text
    )
    proposal = LinkProposal(
        id="L1",
        source_note=source_note.id,
        block_id=block.id,
        query="teorema di Rolle",
        anchor="",
        target_note=target.id,
        kind=LinkKind.theorem_used,
        priority=1,
        essential=True,
        reason="usato nella dimostrazione",
    )
    proposal = resolve_link_proposal(
        proposal,
        block,
        target_title=target.title,
        target_aliases=target.aliases,
        target_kind=target.kind,
        settings=LinkSettings(),
    )
    selected = select_links([proposal], blocks, {note.id: note for note in plan.notes}, LinkSettings())
    assert selected
    plan.links = [proposal]
    return source, blocks, plan, job, path


def test_render_inserts_exact_obsidian_link_and_verifies(tmp_path: Path) -> None:
    source, blocks, plan, job, _ = _build(tmp_path)
    rendered = render_plan(source=source, plan=plan, blocks=blocks, links=plan.links, job=job)
    application = next(item for item in rendered if "Applicazione" in item.path)
    assert "[[Derivate/Teorema di Rolle|teorema di Rolle]]" in application.content
    assert "Per il [[Derivate/Teorema di Rolle|teorema di Rolle]] esiste" in application.content
    report = verify_rendered(source=source, plan=plan, blocks=blocks, links=plan.links, rendered=rendered)
    assert report.ok, report.errors
    # Removing the generated wrapper restores the original body exactly.
    unlinked = application.content.replace(
        "[[Derivate/Teorema di Rolle|teorema di Rolle]]", "teorema di Rolle"
    )
    assert unlinked.endswith(application.body.replace(
        "[[Derivate/Teorema di Rolle|teorema di Rolle]]", "teorema di Rolle"
    ))


def test_render_index_and_original_frontmatter(tmp_path: Path) -> None:
    source = """---
title: Originale
---

# Capitolo

## Sezione

Testo originale.
"""
    blocks = segment_markdown(source).blocks
    plan = build_schema_plan(source=source, blocks=blocks, subject="Analisi")
    job = Job(
        id="JOB2",
        source_path="x.md",
        source_format="markdown",
        source_hash="h",
        vault=str(tmp_path / "vault"),
        subject="Analisi",
    )
    rendered = render_plan(source=source, plan=plan, blocks={b.id: b for b in blocks}, links=[], job=job)
    intro = rendered[0]
    assert intro.content.startswith("---\ntitle: Originale\n---")
    index = render_index(plan=plan, job=job)
    assert "_Indice Analisi.md" in index.path
    assert "[[Introduzione|Introduzione]]" in index.content


def test_apply_to_vault_writes_and_verifies(tmp_path: Path) -> None:
    source, blocks, plan, job, _ = _build(tmp_path)
    from logos.vault import Vault

    rendered = render_plan(source=source, plan=plan, blocks=blocks, links=plan.links, job=job)
    index = render_index(plan=plan, job=job)
    vault = Vault(Path(job.vault), job.subject)
    result = vault.apply(job=job, plan=plan, rendered=rendered, index=index)
    assert len(result.written) == len(rendered) + 1
    assert not vault.verify_files([*rendered, index])
    assert (Path(job.vault) / ".logos" / "manifest.json").exists()
    assert any("Teorema di Rolle.md" in str(path) for path in result.written)


def test_existing_note_is_never_overwritten_by_default(tmp_path: Path) -> None:
    source, blocks, plan, job, _ = _build(tmp_path)
    from logos.vault import Vault, VaultError

    target = Path(job.vault) / "Analisi" / "Derivate" / "Applicazione.md"
    target.parent.mkdir(parents=True)
    target.write_text("Lavoro dell'utente\n", encoding="utf-8")
    rendered = render_plan(source=source, plan=plan, blocks=blocks, links=plan.links, job=job)
    vault = Vault(Path(job.vault), job.subject)
    with pytest.raises(VaultError):
        vault.apply(job=job, plan=plan, rendered=rendered, index=None)
    assert target.read_text(encoding="utf-8") == "Lavoro dell'utente\n"
