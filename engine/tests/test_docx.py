from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document

from logos.convert.docx import ConversionError, inspect_docx, transcribe_docx


@pytest.fixture()
def docx_file(tmp_path: Path) -> Path:
    path = tmp_path / "doc.docx"
    document = Document()
    document.add_heading("Capitolo 1", level=1)
    document.add_paragraph("Un paragrafo di prova con una formula $x^2$.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "a"
    table.cell(0, 1).text = "b"
    table.cell(1, 0).text = "1"
    table.cell(1, 1).text = "2"
    document.save(path)
    return path


def test_inspect_docx(docx_file: Path) -> None:
    info = inspect_docx(docx_file)
    assert info.paragraph_count >= 2
    assert info.table_count == 1
    assert info.word_count > 5
    assert "Capitolo 1" in info.headings


def test_transcribe_docx_requires_pandoc(
    docx_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("logos.convert.docx.shutil.which", lambda _: None)
    with pytest.raises(ConversionError):
        transcribe_docx(docx_file, tmp_path / "job")
