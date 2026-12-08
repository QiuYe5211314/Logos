from __future__ import annotations

from logos.blocks import segment_markdown
from logos.organize import build_schema_plan, validate_plan


def test_toc_pages_are_kept_but_not_used_as_structure() -> None:
    source = """# Documento

# Indice

## 1. Capitolo

### 1.1 Sezione A

### 1.2 Sezione B

### 1.3 Sezione C

### 1.4 Sezione D

### 1.5 Sezione E

## 1. Capitolo

### 1.1 Sezione A

Testo della sezione A.

### 1.2 Sezione B

Testo della sezione B.
"""
    blocks = segment_markdown(source).blocks
    # Blocks 1..7 are the title + the TOC; blocks 8.. are the real chapter.
    for index, block in enumerate(blocks):
        if index == 0:
            block.page = 1
        elif index <= 7:
            block.page = 2
        else:
            block.page = 6
    plan = build_schema_plan(source=source, blocks=blocks, subject="Analisi")
    assert validate_plan(plan, blocks) == []
    assert any("indice rilevato" in warning for warning in plan.warnings)
    assert any(note.title == "Indice del documento" for note in plan.notes)
    assert len(plan.chapters) == 1
    assert {note.chapter for note in plan.notes if note.chapter} == {"1. Capitolo"}
