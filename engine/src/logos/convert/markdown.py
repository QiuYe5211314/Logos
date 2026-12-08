from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..blocks import segment_markdown
from ..models import Block, WordReport
from ..util import atomic_write_bytes, read_json, write_json
from ..verify_words import compare_page


@dataclass
class MarkdownTranscription:
    source: str
    blocks: list[Block]
    reports: list[WordReport] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def write_source(job_dir: Path, source: str) -> Path:
    path = job_dir / "source.md"
    atomic_write_bytes(path, source.encode("utf-8"))
    return path


def blocks_for_source(job_dir: Path, source: str) -> list[Block]:
    result = segment_markdown(source)
    path = job_dir / "blocks.json"
    write_json(path, [block.model_dump() for block in result.blocks])
    if result.warnings:
        warnings_path = job_dir / "blocks.warnings.json"
        write_json(warnings_path, result.warnings)
    return result.blocks


def inspect_markdown(path: Path) -> MarkdownTranscription:
    source = path.read_bytes().decode("utf-8")
    blocks = segment_markdown(source).blocks
    report = compare_page(
        page=1,
        source_text=source,
        markdown=source,
        has_text_layer=True,
    )
    return MarkdownTranscription(source=source, blocks=blocks, reports=[report])


def transcribe_markdown(path: Path, job_dir: Path) -> MarkdownTranscription:
    source = path.read_bytes().decode("utf-8")
    write_source(job_dir, source)
    blocks = blocks_for_source(job_dir, source)
    report = compare_page(page=1, source_text=source, markdown=source, has_text_layer=True)
    write_json(job_dir / "transcription" / "report.json", [report.model_dump()])
    return MarkdownTranscription(source=source, blocks=blocks, reports=[report])


def load_blocks(job_dir: Path) -> list[Block]:
    path = job_dir / "blocks.json"
    if not path.exists():
        raise FileNotFoundError(f"missing blocks file: {path}")
    return [Block.model_validate(item) for item in read_json(path)]
