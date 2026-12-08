from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document

from ..blocks import segment_markdown
from ..models import Block, WordReport
from ..util import word_tokens
from ..verify_words import compare_page
from .markdown import write_source


class ConversionError(RuntimeError):
    pass


@dataclass
class DocxInspection:
    paragraph_count: int
    table_count: int
    word_count: int
    headings: list[str] = field(default_factory=list)


@dataclass
class DocxTranscription:
    source: str
    blocks: list[Block]
    reports: list[WordReport]
    warnings: list[str] = field(default_factory=list)


def inspect_docx(path: Path) -> DocxInspection:
    document = Document(str(path))
    paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
    words = sum(len(word_tokens(text)) for text in paragraphs)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                words += len(word_tokens(cell.text))
    headings = [
        p.text.strip()
        for p in document.paragraphs
        if p.style is not None and p.style.name.lower().startswith("heading") and p.text.strip()
    ]
    return DocxInspection(
        paragraph_count=len(paragraphs),
        table_count=len(document.tables),
        word_count=words,
        headings=headings,
    )


def docx_text(path: Path) -> str:
    document = Document(str(path))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts)


def transcribe_docx(path: Path, job_dir: Path) -> DocxTranscription:
    pandoc = shutil.which("pandoc")
    if not pandoc:
        raise ConversionError(
            "pandoc non trovato: installalo con `sudo pacman -S pandoc` per importare DOCX"
        )
    media_dir = job_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    source_path = job_dir / "source.md"
    command = [
        pandoc,
        "--from=docx",
        "--to=markdown",
        "--wrap=none",
        f"--extract-media={media_dir}",
        "--output",
        str(source_path),
        str(path),
    ]
    proc = subprocess.run(command, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip()[-800:]
        raise ConversionError(f"pandoc failed: {tail}")
    source = source_path.read_text(encoding="utf-8")
    blocks = segment_markdown(source).blocks
    report = compare_page(
        page=1,
        source_text=docx_text(path),
        markdown=source,
        has_text_layer=True,
    )
    write_source(job_dir, source)
    return DocxTranscription(
        source=source,
        blocks=blocks,
        reports=[report],
        warnings=["DOCX conversion via pandoc is the only lossy step; review tables and formulas"],
    )
