from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class SourceFormat(StrEnum):
    markdown = "markdown"
    docx = "docx"
    pdf = "pdf"


class BlockType(StrEnum):
    frontmatter = "frontmatter"
    heading = "heading"
    paragraph = "paragraph"
    list = "list"
    table = "table"
    code = "code"
    math = "math"
    blockquote = "blockquote"
    html = "html"
    image = "image"
    other = "other"


class NoteKind(StrEnum):
    definition = "definition"
    theorem = "theorem"
    method = "method"
    example = "example"
    proof = "proof"
    remark = "remark"
    section = "section"
    chapter = "chapter"


class LinkKind(StrEnum):
    definition = "definition"
    theorem_used = "theorem_used"
    prerequisite = "prerequisite"
    related = "related"


class Stage(StrEnum):
    inspected = "inspected"
    transcribed = "transcribed"
    organized = "organized"
    applied = "applied"
    verified = "verified"
    failed = "failed"


class Block(BaseModel):
    id: str
    index: int
    type: BlockType
    start: int
    end: int
    text: str
    hash: str
    page: int | None = None
    level: int | None = None
    line_start: int | None = None
    line_end: int | None = None


class DocumentInfo(BaseModel):
    source_path: str
    format: SourceFormat
    source_hash: str
    page_count: int = 0
    word_count: int = 0
    title: str | None = None
    has_text_layer: bool | None = None
    warnings: list[str] = Field(default_factory=list)


class Job(BaseModel):
    id: str
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)
    source_path: str
    source_format: SourceFormat
    source_hash: str
    vault: str
    subject: str
    mode: Literal["schema", "auto"] = "schema"
    stage: Stage = Stage.inspected
    provider: str = "deepseek"
    vision_model: str = "deepseek-flash"
    text_model: str = "deepseek-flash"
    page_count: int = 0
    word_count: int = 0
    estimated_cost_usd: float | None = None
    spent_cost_usd: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None
    version: int = 1

    def touch(self) -> None:
        self.updated_at = now_iso()


class Chapter(BaseModel):
    title: str
    folder: str


class Note(BaseModel):
    id: str
    title: str
    path: str
    chapter: str
    kind: NoteKind = NoteKind.section
    aliases: list[str] = Field(default_factory=list)
    start_block: str
    end_block: str
    block_ids: list[str] = Field(default_factory=list)
    part: int | None = None
    generated_title: bool = False

    @property
    def link_name(self) -> str:
        return self.path.removesuffix(".md")


class LinkProposal(BaseModel):
    id: str
    source_note: str
    block_id: str
    query: str
    anchor: str
    target_note: str
    target_link: str = ""
    kind: LinkKind
    priority: int = 3
    essential: bool = False
    reason: str = ""
    start: int | None = None
    end: int | None = None
    status: Literal["proposed", "selected", "rejected", "unresolved"] = "proposed"


class Plan(BaseModel):
    mode: Literal["schema", "auto"]
    chapters: list[Chapter] = Field(default_factory=list)
    notes: list[Note] = Field(default_factory=list)
    links: list[LinkProposal] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    generated_at: str = Field(default_factory=now_iso)


class WordReport(BaseModel):
    page: int
    has_text_layer: bool = True
    source_words: int = 0
    transcribed_words: int = 0
    matched: int = 0
    coverage: float = 0.0
    precision: float = 0.0
    missing: list[str] = Field(default_factory=list)
    extra: list[str] = Field(default_factory=list)
    formula_count: int = 0
    reviewed: bool = False


class CheckResult(BaseModel):
    name: str
    ok: bool
    detail: str = ""


class VerificationReport(BaseModel):
    ok: bool = False
    checks: list[CheckResult] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CostEntry(BaseModel):
    stage: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    image_tokens: int = 0
    usd: float = 0.0
    at: str = Field(default_factory=now_iso)


class CostLedger(BaseModel):
    entries: list[CostEntry] = Field(default_factory=list)

    @property
    def total_usd(self) -> float:
        return round(sum(e.usd for e in self.entries), 6)
