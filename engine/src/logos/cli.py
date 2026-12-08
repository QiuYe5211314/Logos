from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .ai import generate_links, plan_auto
from .config import (
    AppConfig,
    config_path,
    ensure_config,
    load_config,
    save_config,
    set_api_key,
)
from .convert.docx import ConversionError, inspect_docx, transcribe_docx
from .convert.markdown import inspect_markdown, transcribe_markdown
from .convert.pdf import inspect_pdf, transcribe_pdf
from .events import EventWriter
from .jobs import JobError, JobStore
from .links import resolve_link_proposal, select_links
from .model_catalog import models_for_provider
from .models import CostEntry, CostLedger, Job, Plan, SourceFormat, Stage
from .organize import PlanError, build_schema_plan, normalize_plan_kinds
from .preview import render_preview
from .providers import Provider, build_provider
from .providers.base import LLMResponse, ProviderError
from .render import (
    render_index,
    render_plan,
    verify_rendered,
)
from .util import read_json, sha256_file, truncate, word_tokens, write_json
from .vault import ConflictPolicy, Vault, VaultError


def _common_parent() -> argparse.ArgumentParser:
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--json", action="store_true", help="emit NDJSON events on stdout")
    parent.add_argument("--quiet", action="store_true", help="suppress human progress")
    parent.add_argument("--config", type=Path, default=None, help="config file path")
    return parent


def _load(args: argparse.Namespace) -> tuple[AppConfig, JobStore, EventWriter]:
    config = load_config(args.config) if args.config else load_config()
    store = JobStore(config)
    events = EventWriter(json_mode=args.json, quiet=args.quiet)
    return config, store, events


def _record_cost(store: JobStore, job: Job, stage: str, responses: list[LLMResponse]) -> None:
    ledger_path = store.job_dir(job.id) / "cost.json"
    ledger = CostLedger()
    if ledger_path.exists():
        try:
            ledger = CostLedger.model_validate(read_json(ledger_path))
        except (ValueError, json.JSONDecodeError):
            ledger = CostLedger()
    for response in responses:
        ledger.entries.append(
            CostEntry(
                stage=stage,
                model=response.model,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                image_tokens=response.image_tokens,
                usd=response.cost_usd,
            )
        )
    write_json(ledger_path, ledger.model_dump())
    job.spent_cost_usd = ledger.total_usd
    store.save(job)


def _provider(config: AppConfig, events: EventWriter) -> Provider:
    try:
        return build_provider(config)
    except ProviderError as exc:
        events.error(exc.code, str(exc))
        raise


def _format_from_path(path: Path) -> SourceFormat:
    suffix = path.suffix.lower()
    if suffix in {".md", ".markdown"}:
        return SourceFormat.markdown
    if suffix == ".docx":
        return SourceFormat.docx
    if suffix == ".pdf":
        return SourceFormat.pdf
    raise JobError(f"formato non supportato: {suffix or path.name}")


def _job_or_error(store: JobStore, job_id: str) -> Job:
    return store.load(job_id)


def cmd_doctor(args: argparse.Namespace) -> int:
    config, store, events = _load(args)
    checks: list[tuple[str, bool, str]] = []
    checks.append(("config", config_path().exists(), str(config_path())))
    key = config.provider.resolved_api_key()
    checks.append(("api key", bool(key), "DEEPSEEK_API_KEY" if key else "assente"))
    pandoc = shutil.which("pandoc")
    checks.append(("pandoc", bool(pandoc), pandoc or "non installato (serve per DOCX)"))
    tesseract = shutil.which("tesseract")
    checks.append(("tesseract", bool(tesseract), tesseract or "opzionale, per scansioni"))
    obsidian = shutil.which("obsidian")
    checks.append(("obsidian", bool(obsidian), obsidian or "non trovato nel PATH"))
    checks.append(("state", store.root.exists() or True, str(store.root)))
    for name, ok, detail in checks:
        events.info(f"{'OK ' if ok else '-- '} {name}: {detail}")
    if not key:
        events.info("Imposta DEEPSEEK_API_KEY per PDF/auto e per generare link.")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    config, store, events = _load(args)
    path = Path(args.file).expanduser().resolve()
    if not path.exists():
        events.error("E_FILE", f"file non trovato: {path}")
        return 2
    try:
        source_format = _format_from_path(path)
    except JobError as exc:
        events.error("E_FORMAT", str(exc))
        return 2
    vault = Path(args.vault).expanduser() if args.vault else Path.cwd()
    subject = args.subject or path.stem
    source_hash = sha256_file(path)
    page_count = 1
    word_count = 0
    estimated: float | None = None
    info_text = ""
    info: Any
    if source_format is SourceFormat.pdf:
        info = inspect_pdf(path)
        page_count = info.page_count
        word_count = info.word_count
        tiles = {"full": 1, "halves": 2, "quadrants": 4}.get(config.pdf.tile_mode, 1)
        input_tokens = page_count * (tiles * 1024 + 400)
        output_tokens = page_count * 3000
        estimated = (
            input_tokens / 1_000_000 * config.provider.input_price_per_mtok
            + output_tokens / 1_000_000 * config.provider.output_price_per_mtok
        )
        info_text = (
            f"{page_count} pagine, {word_count} parole, "
            f"text layer su {info.text_layer_pages}/{page_count} pagine"
        )
    elif source_format is SourceFormat.docx:
        info = inspect_docx(path)
        word_count = info.word_count
        info_text = f"{info.paragraph_count} paragrafi, {info.table_count} tabelle"
    else:
        info = inspect_markdown(path)
        word_count = sum(len(word_tokens(block.text)) for block in info.blocks)
        info_text = f"{len(info.blocks)} blocchi Markdown"
    job = store.create(
        source_path=path,
        source_format=source_format.value,
        source_hash=source_hash,
        vault=vault,
        subject=subject,
        mode=args.mode,
        page_count=page_count,
        word_count=word_count,
        provider=config.provider.name,
        vision_model=args.vision_model or config.provider.vision_model,
        text_model=args.text_model or config.provider.text_model,
    )
    job.estimated_cost_usd = round(estimated, 6) if estimated is not None else None
    store.save(job)
    write_json(
        store.job_dir(job.id) / "inspect.json",
        {"info": info_text, "format": source_format.value, "estimated_cost_usd": job.estimated_cost_usd},
    )
    events.emit(
        "job",
        id=job.id,
        stage=job.stage.value,
        format=source_format.value,
        pages=page_count,
        words=word_count,
        estimated_cost_usd=job.estimated_cost_usd,
        info=info_text,
        vision_model=job.vision_model,
        text_model=job.text_model,
    )
    if not config.provider.resolved_api_key():
        events.warning("W_KEY", "DeepSeek API key assente: la trascrizione PDF e i link AI non partiranno")
    return 0


def cmd_transcribe(args: argparse.Namespace) -> int:
    config, store, events = _load(args)
    job = _job_or_error(store, args.job)
    job_dir = store.job_dir(job.id)
    events.emit("phase", phase="transcribe", job=job.id)
    result: Any
    if job.source_format is SourceFormat.markdown:
        result = transcribe_markdown(Path(job.source_path), job_dir)
        store.save_blocks(job, result.blocks)
        store.save_reports(job, result.reports)
        job.page_count = 1
        job.word_count = sum(len(word_tokens(b.text)) for b in result.blocks)
    elif job.source_format is SourceFormat.docx:
        result = transcribe_docx(Path(job.source_path), job_dir)
        store.save_blocks(job, result.blocks)
        store.save_reports(job, result.reports)
        job.word_count = sum(len(word_tokens(b.text)) for b in result.blocks)
        for warning in result.warnings:
            job.warnings.append(warning)
            events.warning("W_CONVERT", warning)
    else:
        provider = _provider(config, events)
        result = transcribe_pdf(
            path=Path(job.source_path),
            job_dir=job_dir,
            provider=provider,
            config=config,
            events=events,
            force=getattr(args, "force", False),
            vision_model=job.vision_model,
            spent_usd=job.spent_cost_usd,
            max_cost_usd=config.max_job_cost_usd,
        )
        store.save_blocks(job, result.blocks)
        store.save_reports(job, result.reports)
        job.page_count = len(result.reports)
        job.word_count = len(word_tokens(result.source))
        _record_cost(store, job, "transcribe", result.cost_entries)
        for warning in result.warnings:
            job.warnings.append(warning)
            events.warning("W_PDF", warning)
    job.stage = Stage.transcribed
    store.save(job)
    events.emit(
        "done",
        job=job.id,
        stage=job.stage.value,
        pages=job.page_count,
        words=job.word_count,
        message="trascrizione completata",
    )
    return 0


def _load_blocks_dict(store: JobStore, job: Job) -> dict:
    blocks = store.load_blocks(job)
    return {block.id: block for block in blocks}


def cmd_organize(args: argparse.Namespace) -> int:
    config, store, events = _load(args)
    job = _job_or_error(store, args.job)
    job_dir = store.job_dir(job.id)
    source = store.source_text(job)
    blocks = store.load_blocks(job)
    events.emit("phase", phase="organize", job=job.id, mode=job.mode)
    if getattr(args, "max_links", None) is not None:
        config.links.max_per_note = max(0, min(50, int(args.max_links)))
    responses: list[LLMResponse] = []
    if job.mode == "auto":
        provider = _provider(config, events)
        plan, responses = plan_auto(
            provider=provider,
            config=config,
            blocks=blocks,
            subject=job.subject,
            events=events,
            text_model=job.text_model,
        )
    else:
        if not any(block.type.value == "heading" for block in blocks):
            events.warning(
                "W_NO_HEADINGS",
                "nessun heading riconosciuto: la modalità schema non può rispettare la struttura del documento",
            )
        plan = build_schema_plan(
            source=source,
            blocks=blocks,
            subject=job.subject,
            settings=config.organize,
        )
    if not getattr(args, "no_links", False):
        try:
            provider = build_provider(config)
            existing = Vault(Path(job.vault), job.subject).catalog()
            proposals, link_responses = generate_links(
                provider=provider,
                config=config,
                plan=plan,
                blocks={block.id: block for block in blocks},
                source=source,
                events=events,
                existing=existing,
                text_model=job.text_model,
            )
            responses.extend(link_responses)
            plan.links = proposals
        except ProviderError as exc:
            plan.links = []
            events.warning("W_LINKS", f"link non generati: {exc}")
    else:
        plan.links = []
    store.save_plan(job, plan)
    if responses:
        _record_cost(store, job, "organize", responses)
    reports = store.load_reports(job)
    selected_count = sum(1 for link in plan.links if link.status == "selected")
    preview = render_preview(
        job_dir=job_dir,
        job=job,
        plan=plan,
        reports=reports,
        selected_count=selected_count,
        spent_usd=job.spent_cost_usd,
    )
    job.stage = Stage.organized
    store.save(job)
    events.emit(
        "done",
        job=job.id,
        stage=job.stage.value,
        notes=len(plan.notes),
        links=selected_count,
        preview=str(preview),
        message="organizzazione pronta; controlla l'anteprima",
    )
    return 0


def _render_job(config: AppConfig, store: JobStore, job: Job) -> tuple[Plan, list, list]:
    plan = store.load_plan(job)
    blocks_list = store.load_blocks(job)
    blocks = {block.id: block for block in blocks_list}
    source = store.source_text(job)
    rendered = render_plan(
        source=source,
        plan=plan,
        blocks=blocks,
        links=plan.links,
        job=job,
    )
    return plan, rendered, blocks_list


def cmd_preview(args: argparse.Namespace) -> int:
    _config, store, events = _load(args)
    job = _job_or_error(store, args.job)
    plan = store.load_plan(job)
    reports = store.load_reports(job)
    selected_count = sum(1 for link in plan.links if link.status == "selected")
    path = render_preview(
        job_dir=store.job_dir(job.id),
        job=job,
        plan=plan,
        reports=reports,
        selected_count=selected_count,
        spent_usd=job.spent_cost_usd,
    )
    events.emit("preview", job=job.id, path=str(path), notes=len(plan.notes), links=selected_count)
    if args.open:
        import subprocess

        url = path.resolve().as_uri()
        launcher = shutil.which("omarchy-launch-browser")
        if launcher:
            subprocess.Popen([launcher, url])
        else:
            subprocess.Popen(["xdg-open", url])
    return 0


def cmd_link(args: argparse.Namespace) -> int:
    """Generate links for an existing plan without rebuilding its structure."""
    config, store, events = _load(args)
    job = _job_or_error(store, args.job)
    plan = store.load_plan(job)
    blocks_list = store.load_blocks(job)
    blocks = {block.id: block for block in blocks_list}
    source = store.source_text(job)
    if getattr(args, "max_links", None) is not None:
        config.links.max_per_note = max(0, min(50, int(args.max_links)))
    normalize_plan_kinds(plan)
    provider = _provider(config, events)
    existing = Vault(Path(job.vault), job.subject).catalog()
    proposals, responses = generate_links(
        provider=provider,
        config=config,
        plan=plan,
        blocks=blocks,
        source=source,
        events=events,
        existing=existing,
        text_model=job.text_model,
    )
    plan.links = proposals
    store.save_plan(job, plan)
    _record_cost(store, job, "links", responses)
    selected = sum(1 for proposal in proposals if proposal.status == "selected")
    reports = store.load_reports(job)
    preview = render_preview(
        job_dir=store.job_dir(job.id),
        job=job,
        plan=plan,
        reports=reports,
        selected_count=selected,
        spent_usd=job.spent_cost_usd,
    )
    job.stage = Stage.organized
    store.save(job)
    events.emit(
        "done",
        job=job.id,
        stage=job.stage.value,
        links=selected,
        preview=str(preview),
        message="link generati sul piano esistente",
    )
    return 0


def cmd_relink(args: argparse.Namespace) -> int:
    """Re-select links from the stored proposals without calling the AI again."""
    config, store, events = _load(args)
    job = _job_or_error(store, args.job)
    plan = store.load_plan(job)
    blocks_list = store.load_blocks(job)
    blocks = {block.id: block for block in blocks_list}
    if getattr(args, "max_links", None) is not None:
        config.links.max_per_note = max(0, min(50, int(args.max_links)))
    normalize_plan_kinds(plan)
    targets = {note.id: note for note in plan.notes}
    targets.update(Vault(Path(job.vault), job.subject).catalog())
    # Re-resolve the stored anchors after kind/title improvements; this is
    # local and costs no AI call.
    for proposal in plan.links:
        target = targets.get(proposal.target_note)
        block = blocks.get(proposal.block_id)
        if target is None or block is None or not proposal.query:
            continue
        proposal.status = "proposed"
        proposal.anchor = ""
        proposal.start = None
        proposal.end = None
        resolve_link_proposal(
            proposal,
            block,
            target_title=target.title,
            target_aliases=target.aliases,
            target_kind=target.kind,
            target_text="\n".join(
                blocks[block_id].text
                for block_id in target.block_ids
                if block_id in blocks
            ),
            settings=config.links,
        )
    select_links(plan.links, blocks, targets, config.links)
    store.save_plan(job, plan)
    selected = sum(1 for link in plan.links if link.status == "selected")
    reports = store.load_reports(job)
    preview = render_preview(
        job_dir=store.job_dir(job.id),
        job=job,
        plan=plan,
        reports=reports,
        selected_count=selected,
        spent_usd=job.spent_cost_usd,
    )
    events.emit(
        "done",
        job=job.id,
        stage=job.stage.value,
        links=selected,
        preview=str(preview),
        message="link riselezionati senza nuove chiamate AI",
    )
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    config, store, events = _load(args)
    job = _job_or_error(store, args.job)
    plan, rendered, blocks_list = _render_job(config, store, job)
    blocks = {block.id: block for block in blocks_list}
    source = store.source_text(job)
    if job.source_format is SourceFormat.pdf:
        reports = store.load_reports(job)
        unreviewed = [r.page for r in reports if r.formula_count > 0 and not r.reviewed]
        if unreviewed:
            message = f"pagine con formule non ancora riviste: {unreviewed[:12]}"
            if getattr(args, "require_review", False):
                events.error("E_REVIEW", message)
                return 5
            events.warning("W_REVIEW", message)
    index = render_index(plan=plan, job=job)
    verify = verify_rendered(source=source, plan=plan, blocks=blocks, links=plan.links, rendered=rendered)
    write_json(store.job_dir(job.id) / "verify.json", verify.model_dump())
    if not verify.ok:
        events.error("E_VERIFY", "; ".join(verify.errors[:6]))
        return 5
    if not args.yes and not getattr(args, "dry_run", False):
        events.info("Anteprima pronta. Rilancia con --yes per scrivere nel vault.")
        events.emit("preview", job=job.id, notes=len(plan.notes), links=sum(1 for link in plan.links if link.status == "selected"))
        return 2
    vault = Vault(Path(job.vault), job.subject)
    try:
        result = vault.apply(
            job=job,
            plan=plan,
            rendered=rendered,
            index=index,
            policy=getattr(args, "policy", ConflictPolicy.ABORT),
            dry_run=getattr(args, "dry_run", False),
        )
    except VaultError as exc:
        events.error("E_VAULT", str(exc))
        return 6
    if getattr(args, "dry_run", False):
        events.emit("done", job=job.id, message=f"dry-run: {len(rendered)} note", conflicts=result.conflicts)
        return 0
    errors = vault.verify_files([*rendered, index])
    if errors:
        write_json(store.job_dir(job.id) / "verify_after_apply.json", errors)
        events.error("E_VERIFY_AFTER", "; ".join(errors[:6]))
        job.stage = Stage.organized
        job.error = "; ".join(errors[:3])
        store.save(job)
        return 5
    job.stage = Stage.verified
    store.save(job)
    write_json(store.job_dir(job.id) / "verify_after_apply.json", [])
    events.emit(
        "done",
        job=job.id,
        stage=job.stage.value,
        written=len(result.written),
        skipped=result.skipped,
        backups=[str(path) for path in result.backups],
        message="note scritte e verificate",
    )
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    _config, store, events = _load(args)
    job = _job_or_error(store, args.job)
    reports = store.load_reports(job)
    if not reports:
        events.error("E_REVIEW", "nessuna pagina da revisionare")
        return 2
    if args.all:
        for report in reports:
            report.reviewed = True
    else:
        pages = set()
        for item in args.mark.split(",") if args.mark else []:
            item = item.strip()
            if item.isdigit():
                pages.add(int(item))
        if not pages:
            events.error("E_REVIEW", "usa --mark 1,2 oppure --all")
            return 2
        for report in reports:
            if report.page in pages:
                report.reviewed = True
    store.save_reports(job, reports)
    for report in reports:
        events.emit(
            "review",
            job=job.id,
            page=report.page,
            reviewed=report.reviewed,
            formulas=report.formula_count,
        )
    events.emit(
        "done",
        job=job.id,
        stage=job.stage.value,
        reviewed=sum(1 for report in reports if report.reviewed),
        total=len(reports),
        message="revisione registrata",
    )
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    config, store, events = _load(args)
    job = _job_or_error(store, args.job)
    plan, rendered, blocks_list = _render_job(config, store, job)
    blocks = {block.id: block for block in blocks_list}
    source = store.source_text(job)
    report = verify_rendered(source=source, plan=plan, blocks=blocks, links=plan.links, rendered=rendered)
    write_json(store.job_dir(job.id) / "verify.json", report.model_dump())
    if args.vault:
        vault = Vault(Path(job.vault), job.subject)
        errors = vault.verify_files(rendered)
        if errors:
            report.ok = False
            report.errors.extend(errors)
    events.emit(
        "done" if report.ok else "error",
        job=job.id,
        ok=report.ok,
        checks=[check.model_dump() for check in report.checks],
        errors=report.errors,
        message="verifica superata" if report.ok else "verifica fallita",
    )
    return 0 if report.ok else 5


def cmd_resume(args: argparse.Namespace) -> int:
    _config, store, events = _load(args)
    job = _job_or_error(store, args.job)
    if job.stage in {Stage.inspected, Stage.failed}:
        return cmd_transcribe(args)
    if job.stage is Stage.transcribed:
        return cmd_organize(args)
    if job.stage is Stage.organized:
        if args.yes:
            return cmd_apply(args)
        events.info("Job organizzato. Usa `logos apply JOB --yes` per scrivere.")
        return 0
    if job.stage in {Stage.applied, Stage.verified}:
        events.info("Job già scritto. Usa `logos verify JOB` per ricontrollare.")
        return 0
    events.error("E_STAGE", f"stage non riprendibile: {job.stage.value}")
    return 2


def cmd_jobs(args: argparse.Namespace) -> int:
    _config, store, events = _load(args)
    if args.action == "list":
        for job in store.list_jobs():
            events.info(
                f"{job.id}  {job.stage.value:10}  {job.source_format.value:8}  "
                f"{len(job.subject):20}  {Path(job.source_path).name}"
            )
        return 0
    if not args.job_id:
        events.error("E_USAGE", "specifica un job id")
        return 2
    job = store.load(args.job_id)
    job_dir = store.job_dir(job.id)
    plan = None
    try:
        plan = store.load_plan(job)
    except JobError:
        plan = None
    reports = store.load_reports(job)
    cost_path = job_dir / "cost.json"
    cost = job.spent_cost_usd
    if cost_path.exists():
        try:
            cost = CostLedger.model_validate(read_json(cost_path)).total_usd
        except (ValueError, json.JSONDecodeError):
            cost = job.spent_cost_usd
    summary = {
        "job": job.id,
        "stage": job.stage.value,
        "format": job.source_format.value,
        "source": Path(job.source_path).name,
        "vault": job.vault,
        "subject": job.subject,
        "mode": job.mode,
        "pages": job.page_count,
        "words": job.word_count,
        "vision_model": job.vision_model,
        "text_model": job.text_model,
        "cost_usd": round(cost, 6),
        "chapters": len(plan.chapters) if plan else 0,
        "notes": len(plan.notes) if plan else 0,
        "links_selected": sum(1 for link in plan.links if link.status == "selected") if plan else 0,
        "links_proposed": len(plan.links) if plan else 0,
        "formula_pages": sum(1 for report in reports if report.formula_count > 0),
        "reviewed_pages": sum(1 for report in reports if report.reviewed),
        "warnings": [*job.warnings, *(plan.warnings if plan else [])],
        "preview": str(job_dir / "preview.html") if (job_dir / "preview.html").exists() else "",
    }
    if args.action == "status":
        if args.json:
            print(json.dumps(summary, ensure_ascii=False))
        else:
            events.info(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    events.info(
        json.dumps(
            {
                **job.model_dump(mode="json"),
                "summary": summary,
                "dir": str(job_dir),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_config(args: argparse.Namespace) -> int:
    config, _store, events = _load(args)
    if args.action == "init":
        path = ensure_config(args.config)
        events.info(f"config: {path}")
        return 0
    if args.action == "path":
        events.info(str(config_path()))
        return 0
    if args.action == "get":
        if args.key == "links.max_per_note":
            print(config.links.max_per_note)
            return 0
        if args.key == "provider.vision_model":
            print(config.provider.vision_model)
            return 0
        if args.key == "provider.text_model":
            print(config.provider.text_model)
            return 0
        if args.key == "provider.key_status":
            print("presente" if config.provider.resolved_api_key() else "assente")
            return 0
        events.error("E_KEY", f"chiave non supportata: {args.key}")
        return 2
    if args.action == "show":
        data = config.model_dump()
        data["provider"]["api_key"] = "<redacted>" if config.provider.api_key else None
        events.info(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    if args.action == "set-key":
        key = sys.stdin.readline().strip()
        if not key:
            events.error("E_KEY", "nessuna chiave letta da stdin")
            return 2
        path = set_api_key(key, args.config)
        events.info(f"chiave salvata in {path} (0600)")
        return 0
    if args.action == "set":
        if not args.key or args.value is None:
            events.error("E_USAGE", "usa `config set chiave valore`")
            return 2
        config = load_config(args.config)
        # Support only the documented link limit and model knobs here.
        if args.key == "links.max_per_note":
            config.links.max_per_note = int(args.value)
        elif args.key == "provider.vision_model":
            config.provider.vision_model = args.value
        elif args.key == "provider.text_model":
            config.provider.text_model = args.value
        else:
            events.error("E_KEY", f"chiave non supportata: {args.key}")
            return 2
        save_config(config, args.config)
        events.info(f"{args.key} = {args.value}")
        return 0
    return 2


def cmd_providers(args: argparse.Namespace) -> int:
    config, _store, events = _load(args)
    if args.action == "list":
        events.info(f"provider: {config.provider.name}")
        events.info(f"base_url: {config.provider.base_url}")
        events.info(f"vision_model: {config.provider.vision_model}")
        events.info(f"text_model: {config.provider.text_model}")
        events.info(f"api key: {'presente' if config.provider.resolved_api_key() else 'assente'}")
        return 0
    if args.action == "status":
        payload = {
            "provider": config.provider.name,
            "base_url": config.provider.base_url,
            "key_present": bool(config.provider.resolved_api_key()),
            "vision_model": config.provider.vision_model,
            "text_model": config.provider.text_model,
            "models": [model.model_dump() for model in models_for_provider(config.provider.name)],
            "links": {"max_per_note": config.links.max_per_note},
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            events.info(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    if args.action == "test":
        provider = _provider(config, events)
        if getattr(args, "vision", False):
            with tempfile.TemporaryDirectory(prefix="logos-vision-") as tmp:
                image_path = Path(tmp) / "probe.png"
                image = Image.new("RGB", (400, 160), "white")
                draw = ImageDraw.Draw(image)
                try:
                    font = ImageFont.load_default(size=48)
                except TypeError:
                    font = ImageFont.load_default()
                draw.text((24, 48), "OK 42", fill="black", font=font)
                image.save(image_path)
                response = provider.transcribe_image(
                    model=config.provider.vision_model,
                    system="Reply with exactly the visible text. No commentary.",
                    user="What text is visible in this image?",
                    image_path=image_path,
                    max_tokens=512,
                    temperature=0.0,
                )
            if not response.text.strip():
                events.error(
                    "E_VISION",
                    "il modello non ha restituito testo (token di ragionamento esauriti o immagine illeggibile)",
                )
                return 3
            events.info(f"vision OK ({config.provider.vision_model}): {truncate(response.text, 80)}")
            return 0
        response = provider.complete(
            model=config.provider.text_model,
            system="Reply with the single word OK.",
            user="Test.",
            max_tokens=32,
            temperature=0.0,
        )
        if not response.text.strip():
            events.error("E_PROVIDER", "il modello non ha restituito testo")
            return 3
        events.info(f"provider OK ({config.provider.text_model}): {truncate(response.text, 80)}")
        return 0
    return 2


def build_parser() -> argparse.ArgumentParser:
    common = _common_parent()
    parser = argparse.ArgumentParser(prog="logos", description="Documenti in note Obsidian senza riscrivere il testo.")
    parser.add_argument("--version", action="version", version="logos 0.1.0")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", parents=[common], help="controlla ambiente e configurazione")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("inspect", parents=[common], help="crea un job e stima costo/pagine")
    p.add_argument("file")
    p.add_argument("--vault", required=True)
    p.add_argument("--subject", default="")
    p.add_argument("--mode", choices=["schema", "auto"], default="schema")
    p.add_argument("--vision-model", default=None)
    p.add_argument("--text-model", default=None)
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("transcribe", parents=[common], help="converte/trascrive il documento")
    p.add_argument("job")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_transcribe)

    p = sub.add_parser("organize", parents=[common], help="crea note e link")
    p.add_argument("job")
    p.add_argument("--no-links", action="store_true")
    p.add_argument("--max-links", type=int, default=None)
    p.set_defaults(func=cmd_organize)

    p = sub.add_parser("preview", parents=[common], help="genera l'anteprima HTML")
    p.add_argument("job")
    p.add_argument("--open", action="store_true")
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("relink", parents=[common], help="riseleziona i link già proposti, senza AI")
    p.add_argument("job")
    p.add_argument("--max-links", type=int, default=None)
    p.set_defaults(func=cmd_relink)

    p = sub.add_parser("link", parents=[common], help="genera i link su un piano esistente")
    p.add_argument("job")
    p.add_argument("--max-links", type=int, default=None)
    p.set_defaults(func=cmd_link)

    p = sub.add_parser("apply", parents=[common], help="scrive le note nel vault")
    p.add_argument("job")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--require-review", action="store_true")
    p.add_argument(
        "--policy",
        choices=[ConflictPolicy.ABORT, ConflictPolicy.RENAME, ConflictPolicy.SKIP, ConflictPolicy.OVERWRITE],
        default=ConflictPolicy.ABORT,
    )
    p.set_defaults(func=cmd_apply)

    p = sub.add_parser("verify", parents=[common], help="verifica l'invariante del testo")
    p.add_argument("job")
    p.add_argument("--vault", action="store_true", help="controlla anche i file scritti nel vault")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("review", parents=[common], help="registra la revisione visiva delle pagine")
    p.add_argument("job")
    p.add_argument("--mark", default="", help="pagine separate da virgola, es. 3,4,5")
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("resume", parents=[common], help="riprende il job dallo stage corrente")
    p.add_argument("job")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_resume)

    p = sub.add_parser("jobs", parents=[common], help="elenca o mostra i job")
    p.add_argument("action", choices=["list", "show", "status"])
    p.add_argument("job_id", nargs="?")
    p.set_defaults(func=cmd_jobs)

    p = sub.add_parser("config", parents=[common], help="gestisce la configurazione")
    p.add_argument("action", choices=["init", "path", "show", "set-key", "set", "get"])
    p.add_argument("key", nargs="?")
    p.add_argument("value", nargs="?")
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("providers", parents=[common], help="provider AI")
    p.add_argument("action", choices=["list", "status", "test"])
    p.add_argument("--vision", action="store_true", help="prova il modello vision con un'immagine")
    p.set_defaults(func=cmd_providers)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ProviderError as exc:
        print(f"error [{exc.code}]: {exc}", file=sys.stderr)
        return 3
    except (JobError, PlanError, ConversionError, VaultError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("interrotto; il job è riprendibile con `logos resume`", file=sys.stderr)
        return 130
