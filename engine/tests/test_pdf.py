from __future__ import annotations

from pathlib import Path

from reportlab.pdfgen import canvas

from logos.config import AppConfig
from logos.convert.pdf import inspect_pdf, render_page_images, transcribe_pdf
from logos.events import EventWriter
from logos.providers.mock import MockProvider
from logos.verify_words import compare_page


def _make_pdf(path: Path) -> None:
    pdf = canvas.Canvas(str(path), pagesize=(595, 842))
    pdf.setFont("Helvetica", 12)
    pdf.drawString(72, 760, "Teorema di Rolle")
    pdf.drawString(72, 740, "Sia f continua su [a,b] e derivabile in (a,b) con f(a)=f(b).")
    pdf.drawString(72, 720, "Allora esiste c tale che f'(c)=0.")
    pdf.showPage()
    pdf.drawString(72, 760, "Teorema di Lagrange")
    pdf.drawString(72, 740, "Esiste c con f'(c) = (f(b)-f(a))/(b-a).")
    pdf.showPage()
    pdf.save()


def test_inspect_pdf_counts_pages_and_text(tmp_path: Path) -> None:
    path = tmp_path / "test.pdf"
    _make_pdf(path)
    info = inspect_pdf(path)
    assert info.page_count == 2
    assert info.text_layer_pages == 2
    assert info.word_count > 10


def test_render_page_tiles(tmp_path: Path) -> None:
    import pypdfium2 as pdfium

    path = tmp_path / "test.pdf"
    _make_pdf(path)
    doc = pdfium.PdfDocument(path)
    try:
        page = doc[0]
        full = render_page_images(page, page_number=1, dpi=120, out_dir=tmp_path / "pages")
        assert len(full) == 1
        assert full[0].path.exists()
        halves = render_page_images(
            page, page_number=1, dpi=120, out_dir=tmp_path / "pages", tile_mode="halves"
        )
        assert len(halves) == 2
        assert all(item.path.exists() for item in halves)
    finally:
        doc.close()


def test_transcribe_pdf_with_mock_provider(tmp_path: Path) -> None:
    path = tmp_path / "test.pdf"
    _make_pdf(path)
    job_dir = tmp_path / "job"
    config = AppConfig()
    config.pdf.dpi = 120
    provider = MockProvider(
        vision="# Teorema di Rolle\n\nSia f continua su [a,b] e derivabile in (a,b).\n\n"
        "Allora esiste c tale che f'(c)=0.\n"
    )
    result = transcribe_pdf(
        path=path,
        job_dir=job_dir,
        provider=provider,
        config=config,
        events=EventWriter(json_mode=True, quiet=True),
    )
    assert result.source
    assert result.blocks
    assert (job_dir / "source.md").exists()
    assert (job_dir / "pages" / "page-0001.png").exists()
    assert len(result.reports) == 2
    assert all(report.transcribed_words > 0 for report in result.reports)


def test_word_check_tolerates_dropped_ligatures() -> None:
    report = compare_page(
        page=1,
        source_text="La funzione aerma graco e continua.",
        markdown="La funzione afferma grafico e continua.",
    )
    assert report.coverage > 0.9
