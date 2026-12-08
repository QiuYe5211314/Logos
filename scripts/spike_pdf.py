#!/usr/bin/env python3
"""M0 PDF spike: compare full page vs tiled vision transcription.

Run from the repository:
    uv run --project engine python scripts/spike_pdf.py \
        "/path/to/formulas.pdf" --pages 43,44,49,53

The PDF is never copied into the repository. Outputs go to /tmp/logos-spike
unless --out is given. Requires DEEPSEEK_API_KEY (or config.toml).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pypdfium2 as pdfium

from logos.config import load_config
from logos.convert.pdf import _page_text, render_page_images
from logos.providers import build_provider
from logos.providers.base import ProviderError
from logos.prompts import TRANSCRIBE_SYSTEM
from logos.verify_words import compare_page


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", default="43,44,49,53")
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--out", type=Path, default=Path("/tmp/logos-spike"))
    parser.add_argument("--tiles", default="full,halves,quadrants")
    args = parser.parse_args()
    pages = [int(item) for item in args.pages.split(",") if item.strip()]
    modes = [item.strip() for item in args.tiles.split(",") if item.strip()]
    config = load_config()
    try:
        provider = build_provider(config)
    except ProviderError as exc:
        print(f"Provider error: {exc}", file=sys.stderr)
        return 3
    args.out.mkdir(parents=True, exist_ok=True)
    report = []
    doc = pdfium.PdfDocument(args.pdf)
    try:
        for page_number in pages:
            page = doc[page_number - 1]
            source_text = _page_text(page)
            for mode in modes:
                started = time.monotonic()
                images = render_page_images(
                    page,
                    page_number=page_number,
                    dpi=args.dpi,
                    out_dir=args.out / f"page-{page_number:03d}" / mode,
                    tile_mode=mode,
                    overlap=config.pdf.tile_overlap,
                )
                parts = []
                for image in images:
                    prompt = f"Page {page_number}. Region: {image.region}. Transcribe faithfully."
                    response = provider.transcribe_image(
                        model=config.provider.vision_model,
                        system=TRANSCRIBE_SYSTEM,
                        user=prompt,
                        image_path=image.path,
                        max_tokens=config.pdf.max_output_tokens,
                    )
                    parts.append(response.text.strip())
                markdown = "\n\n".join(parts)
                elapsed = time.monotonic() - started
                word_report = compare_page(
                    page=page_number,
                    source_text=source_text,
                    markdown=markdown,
                )
                destination = args.out / f"page-{page_number:03d}" / f"{mode}.md"
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(markdown + "\n", encoding="utf-8")
                entry = {
                    "page": page_number,
                    "mode": mode,
                    "tiles": len(images),
                    "seconds": round(elapsed, 2),
                    "coverage": word_report.coverage,
                    "precision": word_report.precision,
                    "formulas": word_report.formula_count,
                    "missing": word_report.missing[:10],
                    "extra": word_report.extra[:10],
                    "file": str(destination),
                }
                report.append(entry)
                print(json.dumps(entry, ensure_ascii=False))
    finally:
        doc.close()
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nReport: {args.out / 'report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
