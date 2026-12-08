from __future__ import annotations

from logos.blocks import segment_markdown
from logos.models import BlockType
from logos.organize import build_schema_plan, validate_plan


def test_segment_covers_all_source(sample_markdown: str) -> None:
    result = segment_markdown(sample_markdown)
    assert result.blocks
    covered = bytearray(len(sample_markdown))
    for block in result.blocks:
        covered[block.start : block.end] = b"\x01" * (block.end - block.start)
        assert sample_markdown[block.start : block.end] == block.text
    for index, char in enumerate(sample_markdown):
        if not char.isspace():
            assert covered[index], f"uncovered {sample_markdown[index:index+30]!r}"


def test_frontmatter_is_preserved() -> None:
    source = "---\ntitle: Test\naliases:\n- T\n---\n\n# Capitolo\n\nTesto.\n"
    result = segment_markdown(source)
    assert result.blocks[0].type is BlockType.frontmatter
    assert result.blocks[0].text == "---\ntitle: Test\naliases:\n- T\n---\n"
    assert result.blocks[1].type is BlockType.heading


def test_math_block_is_typed_as_math() -> None:
    source = "# T\n\n$$\n\\int_0^1 x dx\n$$\n"
    result = segment_markdown(source)
    assert result.blocks[-1].type is BlockType.math


def test_schema_plan_is_contiguous_and_complete(sample_markdown: str) -> None:
    blocks = segment_markdown(sample_markdown).blocks
    plan = build_schema_plan(source=sample_markdown, blocks=blocks, subject="Analisi")
    assert validate_plan(plan, blocks) == []
    assert [block_id for note in plan.notes for block_id in note.block_ids] == [b.id for b in blocks]
    assert plan.notes[0].path == "Introduzione.md"


def test_schema_plan_chapters(sample_markdown: str) -> None:
    blocks = segment_markdown(sample_markdown).blocks
    plan = build_schema_plan(source=sample_markdown, blocks=blocks, subject="Analisi")
    chapters = {chapter.title for chapter in plan.chapters}
    assert chapters == {"Derivate", "Integrali"}
    assert any(note.title == "Teorema di Rolle" and note.chapter == "Derivate" for note in plan.notes)
