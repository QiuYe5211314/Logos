from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LTTextContainer
from PIL import Image

from ..config import AppConfig
from ..events import EventWriter
from ..models import Block, WordReport
from ..providers.base import LLMResponse, Provider
from ..util import (
    atomic_write_text,
    read_json,
    sha256_file,
    word_tokens,
    write_json,
)
from ..verify_words import compare_page
from .markdown import blocks_for_source, write_source

_MATH_FONTS = ("CMMI", "CMSY", "MSBM", "CMEX", "CMBSY", "CMBSY")


@dataclass
class PdfInspection:
    page_count: int
    word_count: int
    text_layer_pages: int
    math_scores: dict[int, float] = field(default_factory=dict)
    title: str = ""

    @property
    def has_text_layer(self) -> bool:
        return self.text_layer_pages > 0


@dataclass
class PageImage:
    page: int
    index: int
    total: int
    path: Path
    width: int
    height: int
    region: str


@dataclass
class PdfTranscription:
    source: str
    blocks: list[Block]
    reports: list[WordReport]
    images: list[PageImage]
    cost_entries: list[LLMResponse] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _page_text(page) -> str:
    textpage = page.get_textpage()
    text = textpage.get_text_bounded()
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _math_scores(path: Path) -> dict[int, float]:
    scores: dict[int, float] = {}
    try:
        for page_number, layout in enumerate(extract_pages(path), start=1):
            chars = 0
            math = 0
            for element in layout:
                if not isinstance(element, LTTextContainer):
                    continue
                for line in element:
                    for char in line:
                        if not isinstance(char, LTChar):
                            continue
                        chars += 1
                        if any(font in char.fontname for font in _MATH_FONTS):
                            math += 1
            scores[page_number] = round(math / max(1, chars), 4)
    except Exception:
        return {}
    return scores


def inspect_pdf(path: Path) -> PdfInspection:
    doc = pdfium.PdfDocument(path)
    try:
        texts = [_page_text(doc[index]) for index in range(len(doc))]
    finally:
        doc.close()
    words = sum(len(word_tokens(text)) for text in texts)
    scores = _math_scores(path)
    text_pages = sum(1 for text in texts if len(word_tokens(text)) >= 5)
    title = ""
    if texts:
        title = texts[0].splitlines()[0].strip() if texts[0].splitlines() else ""
    return PdfInspection(
        page_count=len(texts),
        word_count=words,
        text_layer_pages=text_pages,
        math_scores=scores,
        title=title,
    )


def _save_image(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)


def render_page_images(
    page,
    *,
    page_number: int,
    dpi: int,
    out_dir: Path,
    tile_mode: str = "full",
    overlap: float = 0.12,
) -> list[PageImage]:
    scale = dpi / 72.0
    bitmap = page.render(scale=scale)
    image = bitmap.to_pil().convert("RGB")
    width, height = image.size
    base = out_dir / f"page-{page_number:04d}"
    base.parent.mkdir(parents=True, exist_ok=True)

    if tile_mode == "full":
        path = base.with_suffix(".png")
        _save_image(image, path)
        return [PageImage(page_number, 1, 1, path, width, height, "full")]

    tiles: list[tuple[str, Image.Image]] = []
    if tile_mode == "halves":
        overlap_px = int(height * overlap / 2)
        middle = height // 2
        tiles.append(("top", image.crop((0, 0, width, min(height, middle + overlap_px)))))
        tiles.append(("bottom", image.crop((0, max(0, middle - overlap_px), width, height))))
    elif tile_mode == "quadrants":
        overlap_x = int(width * overlap / 2)
        overlap_y = int(height * overlap / 2)
        middle_x, middle_y = width // 2, height // 2
        boxes = {
            "top-left": (0, 0, min(width, middle_x + overlap_x), min(height, middle_y + overlap_y)),
            "top-right": (max(0, middle_x - overlap_x), 0, width, min(height, middle_y + overlap_y)),
            "bottom-left": (0, max(0, middle_y - overlap_y), min(width, middle_x + overlap_x), height),
            "bottom-right": (max(0, middle_x - overlap_x), max(0, middle_y - overlap_y), width, height),
        }
        for name, box in boxes.items():
            tiles.append((name, image.crop(box)))
    else:
        raise ValueError(f"unknown tile mode: {tile_mode}")

    result: list[PageImage] = []
    for index, (region, tile) in enumerate(tiles, start=1):
        path = base.parent / f"{base.name}-{index}.png"
        _save_image(tile, path)
        result.append(PageImage(page_number, index, len(tiles), path, tile.width, tile.height, region))
    return result


def _page_prompt(page: int, total: int, tile: PageImage | None) -> str:
    from ..prompts import transcribe_user

    if tile is None or tile.total == 1:
        return transcribe_user(page=page, total=total, region="full page")
    return transcribe_user(
        page=page,
        total=total,
        region=f"tile {tile.index}/{tile.total} ({tile.region}); preserve reading order and ignore overlap with adjacent tiles",
    )


def _clean_transcription(text: str) -> str:
    text = text.strip()
    if text.startswith("```") and text.endswith("```"):
        lines = text.splitlines()
        if len(lines) >= 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
            text = "\n".join(lines[1:-1]).strip()
    return text


def transcribe_pdf(
    *,
    path: Path,
    job_dir: Path,
    provider: Provider,
    config: AppConfig,
    events: EventWriter,
    force: bool = False,
    tile_mode: str | None = None,
    vision_model: str | None = None,
    spent_usd: float = 0.0,
    max_cost_usd: float | None = None,
) -> PdfTranscription:
    from ..prompts import PROMPT_VERSION, TRANSCRIBE_SYSTEM

    pages_dir = job_dir / "pages"
    transcript_dir = job_dir / "transcription"
    transcript_dir.mkdir(parents=True, exist_ok=True)
    pages_dir.mkdir(parents=True, exist_ok=True)
    mode = tile_mode or config.pdf.tile_mode
    if mode == "auto":
        mode = "full"
    model_name = vision_model or config.provider.vision_model

    doc = pdfium.PdfDocument(path)
    page_count = len(doc)
    texts: list[str] = []
    reports: list[WordReport] = []
    images: list[PageImage] = []
    cost_entries: list[LLMResponse] = []
    warnings: list[str] = []
    page_spent = spent_usd

    try:
        for page_index in range(page_count):
            page_number = page_index + 1
            if max_cost_usd is not None and page_spent >= max_cost_usd:
                from ..providers.base import ProviderError

                raise ProviderError(
                    f"budget del job raggiunto (${page_spent:.4f} >= ${max_cost_usd:.4f})",
                    code="E_BUDGET",
                    retryable=False,
                )
            page = doc[page_index]
            source_text = _page_text(page).strip()
            page_images = render_page_images(
                page,
                page_number=page_number,
                dpi=config.pdf.dpi,
                out_dir=pages_dir,
                tile_mode=mode,
                overlap=config.pdf.tile_overlap,
            )
            images.extend(page_images)
            cache_path = transcript_dir / f"page-{page_number:04d}.json"
            cache_key = {
                "image_hashes": [sha256_file(item.path) for item in page_images],
                "model": model_name,
                "tile_mode": mode,
                "prompt_version": PROMPT_VERSION,
                "reasoning_effort": config.provider.vision_reasoning_effort,
            }
            if cache_path.exists() and not force:
                cached = read_json(cache_path)
                key_ok = cached.get("key") == cache_key
                if not key_ok:
                    # Older caches predate the reasoning_effort field. A
                    # non-empty transcription produced with the same model,
                    # tile mode and prompt is still valid; an empty one is a
                    # truncated thinking response and must be retried.
                    old = cached.get("key") or {}
                    key_ok = (
                        bool(str(cached.get("text", "")).strip())
                        and old.get("model") == cache_key["model"]
                        and old.get("tile_mode") == cache_key["tile_mode"]
                        and old.get("prompt_version") == cache_key["prompt_version"]
                    )
                if key_ok:
                    text = cached.get("text", "")
                    texts.append(text)
                    reports.append(
                        WordReport.model_validate(cached["report"])
                        if "report" in cached
                        else compare_page(page=page_number, source_text=source_text, markdown=text)
                    )
                    events.emit(
                        "progress",
                        phase="transcribe",
                        label=f"page {page_number} (cache)",
                        done=page_number,
                        total=page_count,
                    )
                    continue

            page_parts: list[str] = []
            page_responses: list[LLMResponse] = []
            for tile in page_images:
                prompt = _page_prompt(page_number, page_count, tile)
                response = provider.transcribe_image(
                    model=model_name,
                    system=TRANSCRIBE_SYSTEM,
                    user=prompt,
                    image_path=tile.path,
                    max_tokens=config.pdf.max_output_tokens,
                    temperature=config.pdf.temperature,
                )
                page_responses.append(response)
                page_parts.append(_clean_transcription(response.text))
            page_text = "\n\n".join(part for part in page_parts if part)
            if len(page_parts) > 1:
                warnings.append(
                    f"page {page_number}: transcribed in {len(page_parts)} tiles; overlap may need review"
                )
            report = compare_page(
                page=page_number,
                source_text=source_text,
                markdown=page_text,
                has_text_layer=len(word_tokens(source_text)) >= 5,
            )
            reports.append(report)
            cost_entries.extend(page_responses)
            page_spent += sum(response.cost_usd for response in page_responses)
            write_json(
                cache_path,
                {
                    "key": cache_key,
                    "text": page_text,
                    "report": report.model_dump(),
                },
            )
            atomic_write_text(transcript_dir / f"page-{page_number:04d}.md", page_text + "\n")
            texts.append(page_text)
            events.emit(
                "progress",
                phase="transcribe",
                label=f"page {page_number}",
                done=page_number,
                total=page_count,
                coverage=report.coverage,
                formulas=report.formula_count,
            )
    finally:
        doc.close()

    source = "\n\n".join(texts).strip() + "\n"
    write_source(job_dir, source)
    blocks = blocks_for_source(job_dir, source)
    # Assign page numbers from the page text ranges.
    page_ranges: list[tuple[int, int, int]] = []
    cursor = 0
    for number, text in enumerate(texts, start=1):
        start = cursor
        end = start + len(text)
        page_ranges.append((number, start, end))
        cursor = end + 2  # join separator
    for block in blocks:
        for number, start, end in page_ranges:
            if start <= block.start < end:
                block.page = number
                break
        else:
            block.page = page_ranges[-1][0] if page_ranges else None
    write_source(job_dir, source)
    write_json(job_dir / "transcription" / "report.json", [r.model_dump() for r in reports])
    write_json(job_dir / "transcription" / "blocks.json", [b.model_dump() for b in blocks])
    return PdfTranscription(
        source=source,
        blocks=blocks,
        reports=reports,
        images=images,
        cost_entries=cost_entries,
        warnings=warnings,
    )


def blocks_for_pdf(job_dir: Path, source: str) -> list[Block]:
    return blocks_for_source(job_dir, source)


def page_text_preview(path: Path, page_number: int) -> str:
    doc = pdfium.PdfDocument(path)
    try:
        if page_number < 1 or page_number > len(doc):
            raise IndexError("page out of range")
        return _page_text(doc[page_number - 1]).strip()
    finally:
        doc.close()


def formula_density_from_markdown(markdown: str) -> float:
    from ..verify_words import count_formulas, strip_math_and_code

    formulas = count_formulas(markdown)
    words = max(1, len(word_tokens(strip_math_and_code(markdown))))
    return round(formulas / words * 100, 4)


def clean_pdf_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return text.strip()
