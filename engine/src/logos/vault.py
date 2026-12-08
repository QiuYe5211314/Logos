from __future__ import annotations

import fcntl
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml

from .jobs import JobStore
from .models import Job, Note, Plan
from .organize import infer_note_kind
from .render import RenderedNote
from .util import atomic_write_text, read_json, sanitize_filename, write_json


class VaultError(RuntimeError):
    pass


class ConflictPolicy:
    ABORT = "abort"
    RENAME = "rename"
    SKIP = "skip"
    OVERWRITE = "overwrite"


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


@contextmanager
def vault_lock(vault: Path) -> Iterator[None]:
    logos_dir = vault / ".logos"
    logos_dir.mkdir(parents=True, exist_ok=True)
    lock_path = logos_dir / "lock"
    with lock_path.open("a+", encoding="utf-8") as fh:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise VaultError(f"vault is locked by another Logos process: {lock_path}") from exc
        try:
            fh.seek(0)
            fh.truncate()
            fh.write(str(__import__("os").getpid()))
            fh.flush()
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


@dataclass
class ApplyResult:
    written: list[Path]
    skipped: list[str]
    backups: list[Path]
    conflicts: list[str]


class Vault:
    def __init__(self, root: Path, subject: str) -> None:
        self.root = root.expanduser().resolve()
        self.subject = subject.strip()
        self.subject_dir = (self.root / sanitize_filename(self.subject, fallback="Logos")).resolve()
        self._assert_inside(self.subject_dir, self.root)
        self.logos_dir = self.root / ".logos"
        self.manifest_path = self.logos_dir / "manifest.json"

    @staticmethod
    def _assert_inside(path: Path, root: Path) -> None:
        try:
            path.resolve().relative_to(root.resolve())
        except ValueError as exc:
            raise VaultError(f"path escapes vault: {path}") from exc

    def ensure(self) -> None:
        if not self.root.exists():
            self.root.mkdir(parents=True, exist_ok=True)
        if not self.root.is_dir():
            raise VaultError(f"vault path is not a directory: {self.root}")
        self.subject_dir.mkdir(parents=True, exist_ok=True)
        self.logos_dir.mkdir(parents=True, exist_ok=True)

    def manifest(self) -> dict:
        if not self.manifest_path.exists():
            return {"version": 1, "files": {}, "jobs": {}}
        data = read_json(self.manifest_path)
        data.setdefault("version", 1)
        data.setdefault("files", {})
        data.setdefault("jobs", {})
        return data

    def is_generated(self, relative: str) -> bool:
        entry = self.manifest().get("files", {}).get(relative)
        return bool(entry and entry.get("generated"))

    def catalog(self, *, exclude_subject: bool = False) -> dict[str, Note]:
        if not self.root.exists():
            return {}
        notes: dict[str, Note] = {}
        for path in sorted(self.root.rglob("*.md")):
            relative = path.relative_to(self.root)
            if any(part in {".obsidian", ".trash", ".logos"} for part in relative.parts):
                continue
            if path.name.startswith("_Indice"):
                continue
            if exclude_subject and relative.parts and relative.parts[0] == self.subject_dir.name:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            title, aliases = _frontmatter_title(text)
            if not title:
                title = path.stem
            kind = infer_note_kind(title)
            notes[f"E:{relative.as_posix()}"] = Note(
                id=f"E:{relative.as_posix()}",
                title=title,
                path=relative.as_posix(),
                chapter=relative.parts[0] if len(relative.parts) > 1 else "",
                kind=kind,
                aliases=list(dict.fromkeys([title, *aliases])),
                start_block="",
                end_block="",
                block_ids=[],
            )
        return notes

    def apply(
        self,
        *,
        job: Job,
        plan: Plan,
        rendered: list[RenderedNote],
        index: RenderedNote | None,
        policy: str = ConflictPolicy.ABORT,
        dry_run: bool = False,
    ) -> ApplyResult:
        self.ensure()
        written: list[Path] = []
        skipped: list[str] = []
        backups: list[Path] = []
        conflicts: list[str] = []
        with vault_lock(self.root):
            staging_root = self.logos_dir / "staging" / job.id
            if staging_root.exists():
                shutil.rmtree(staging_root)
            staging_root.mkdir(parents=True)
            all_items = list(rendered) + ([index] if index else [])
            resolved: list[RenderedNote] = []
            for item in all_items:
                target = self.subject_dir / item.path
                self._assert_inside(target, self.root)
                relative = target.relative_to(self.root).as_posix()
                if target.exists() and not self.is_generated(relative):
                    conflicts.append(relative)
                    if policy == ConflictPolicy.ABORT:
                        raise VaultError(
                            f"existing note would be overwritten: {relative} (policy=abort)"
                        )
                    if policy == ConflictPolicy.SKIP:
                        skipped.append(relative)
                        continue
                    if policy == ConflictPolicy.RENAME:
                        target = self._renamed_target(target)
                        item = RenderedNote(
                            path=target.relative_to(self.subject_dir).as_posix(),
                            content=item.content,
                            body=item.body,
                            has_generated_frontmatter=item.has_generated_frontmatter,
                            note_id=item.note_id,
                        )
                    elif policy == ConflictPolicy.OVERWRITE:
                        backup = self.logos_dir / "backups" / job.id / target.relative_to(self.root)
                        backup.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(target, backup)
                        backups.append(backup)
                resolved.append(item)
                staging = staging_root / item.path
                atomic_write_text(staging, item.content)
            if dry_run:
                shutil.rmtree(staging_root, ignore_errors=True)
                return ApplyResult(written=[], skipped=skipped, backups=backups, conflicts=conflicts)

            manifest = self.manifest()
            for item in resolved:
                target = self.subject_dir / item.path
                self._assert_inside(target, self.root)
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic_write_text(target, item.content)
                relative = target.relative_to(self.root).as_posix()
                manifest["files"][relative] = {
                    "job": job.id,
                    "generated": True,
                    "source": Path(job.source_path).name,
                }
                written.append(target)
            manifest["jobs"][job.id] = {
                "source": job.source_path,
                "subject": job.subject,
                "notes": len(rendered),
                "at": _now(),
            }
            write_json(self.manifest_path, manifest)
            shutil.rmtree(staging_root, ignore_errors=True)
        return ApplyResult(written=written, skipped=skipped, backups=backups, conflicts=conflicts)

    def _renamed_target(self, target: Path) -> Path:
        base = target.stem
        suffix = target.suffix
        index = 2
        candidate = target
        while candidate.exists():
            candidate = target.with_name(f"{base} ({index}){suffix}")
            index += 1
        return candidate

    def verify_files(self, rendered: list[RenderedNote]) -> list[str]:
        errors: list[str] = []
        for item in rendered:
            target = self.subject_dir / item.path
            if not target.exists():
                errors.append(f"missing note: {item.path}")
                continue
            if target.read_text(encoding="utf-8") != item.content:
                errors.append(f"note content differs: {item.path}")
        return errors


def _frontmatter_title(text: str) -> tuple[str, list[str]]:
    if not text.startswith("---\n"):
        return "", []
    end = text.find("\n---\n", 4)
    if end == -1:
        return "", []
    try:
        data = yaml.safe_load(text[4:end]) or {}
    except yaml.YAMLError:
        return "", []
    title = str(data.get("title") or "").strip()
    aliases_raw = data.get("aliases") or []
    if isinstance(aliases_raw, str):
        aliases = [aliases_raw]
    elif isinstance(aliases_raw, list):
        aliases = [str(item) for item in aliases_raw if str(item).strip()]
    else:
        aliases = []
    return title, aliases


def catalog_for_job(store: JobStore, job: Job) -> dict[str, Note]:
    vault = Vault(Path(job.vault), job.subject)
    return vault.catalog(exclude_subject=True)
