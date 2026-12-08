from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from .config import AppConfig
from .models import Block, Job, Plan, Stage, WordReport
from .util import atomic_write_text, read_json, sanitize_filename, slugify, write_json


class JobError(RuntimeError):
    pass


class JobStore:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.root = config.path_for_state() / "jobs"

    def create(
        self,
        *,
        source_path: Path,
        source_format: str,
        source_hash: str,
        vault: Path,
        subject: str,
        mode: str,
        page_count: int = 0,
        word_count: int = 0,
        provider: str | None = None,
        vision_model: str | None = None,
        text_model: str | None = None,
    ) -> Job:
        if not source_path.exists():
            raise JobError(f"source file not found: {source_path}")
        vault = vault.expanduser().resolve()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = f"{stamp}-{slugify(source_path.stem)}"
        job_id = base
        counter = 2
        while (self.root / job_id).exists():
            job_id = f"{base}-{counter}"
            counter += 1
        job = Job(
            id=job_id,
            source_path=str(source_path.resolve()),
            source_format=source_format,  # type: ignore[arg-type]
            source_hash=source_hash,
            vault=str(vault),
            subject=subject.strip(),
            mode=mode,  # type: ignore[arg-type]
            stage=Stage.inspected,
            provider=provider or self.config.provider.name,
            vision_model=vision_model or self.config.provider.vision_model,
            text_model=text_model or self.config.provider.text_model,
            page_count=page_count,
            word_count=word_count,
        )
        job_dir = self.job_dir(job.id)
        job_dir.mkdir(parents=True, exist_ok=False)
        os.chmod(job_dir, 0o700)
        self.save(job)
        return job

    def job_dir(self, job_id: str) -> Path:
        if "/" in job_id or ".." in job_id or not job_id.strip():
            raise JobError("invalid job id")
        return self.root / job_id

    def save(self, job: Job) -> None:
        job.touch()
        write_json(self.job_dir(job.id) / "job.json", job.model_dump())

    def load(self, job_id: str) -> Job:
        path = self.job_dir(job_id) / "job.json"
        if not path.exists():
            raise JobError(f"job not found: {job_id}")
        return Job.model_validate(read_json(path))

    def list_jobs(self) -> list[Job]:
        if not self.root.exists():
            return []
        jobs: list[Job] = []
        for path in sorted(self.root.iterdir(), reverse=True):
            if not path.is_dir():
                continue
            try:
                jobs.append(self.load(path.name))
            except (JobError, json.JSONDecodeError, ValueError):
                continue
        return jobs

    def save_plan(self, job: Job, plan: Plan) -> None:
        write_json(self.job_dir(job.id) / "plan" / "plan.json", plan.model_dump())

    def load_plan(self, job: Job) -> Plan:
        path = self.job_dir(job.id) / "plan" / "plan.json"
        if not path.exists():
            raise JobError(f"plan not found for job {job.id}")
        return Plan.model_validate(read_json(path))

    def save_blocks(self, job: Job, blocks: list[Block]) -> None:
        write_json(self.job_dir(job.id) / "blocks.json", [block.model_dump() for block in blocks])

    def load_blocks(self, job: Job) -> list[Block]:
        path = self.job_dir(job.id) / "blocks.json"
        if not path.exists():
            raise JobError(f"blocks not found for job {job.id}")
        return [Block.model_validate(item) for item in read_json(path)]

    def save_reports(self, job: Job, reports: list[WordReport]) -> None:
        write_json(
            self.job_dir(job.id) / "transcription" / "report.json",
            [report.model_dump() for report in reports],
        )

    def load_reports(self, job: Job) -> list[WordReport]:
        path = self.job_dir(job.id) / "transcription" / "report.json"
        if not path.exists():
            return []
        return [WordReport.model_validate(item) for item in read_json(path)]

    def source_text(self, job: Job) -> str:
        path = self.job_dir(job.id) / "source.md"
        if not path.exists():
            raise JobError(f"source.md not found for job {job.id}")
        return path.read_text(encoding="utf-8")

    def vault_dir(self, job: Job) -> Path:
        subject = sanitize_filename(job.subject, fallback="Logos") if job.subject else "Logos"
        candidate = (Path(job.vault) / subject).resolve()
        vault = Path(job.vault).resolve()
        try:
            candidate.relative_to(vault)
        except ValueError as exc:
            raise JobError(f"subject folder escapes vault: {subject}") from exc
        return candidate

    def add_event(self, job: Job, payload: dict[str, object]) -> None:
        path = self.job_dir(job.id) / "events.ndjson"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")


def read_events(job_dir: Path) -> list[dict[str, object]]:
    path = job_dir / "events.ndjson"
    if not path.exists():
        return []
    events: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def write_job_note(path: Path, text: str) -> None:
    atomic_write_text(path, text)
