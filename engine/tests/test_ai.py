from __future__ import annotations

import json

from logos.ai import _chunk_note_blocks, generate_links, plan_auto
from logos.blocks import segment_markdown
from logos.config import AppConfig
from logos.events import EventWriter
from logos.models import NoteKind
from logos.organize import build_schema_plan, validate_plan
from logos.providers.mock import MockProvider


def test_auto_plan_from_ai_boundaries() -> None:
    source = """# Documento

## Capitolo

### Definizione di derivata

Testo della definizione.

### Teorema di Rolle

Testo del teorema.
"""
    blocks = segment_markdown(source).blocks
    payload = {
        "chapters": [
            {
                "title": "Capitolo",
                "notes": [
                    {
                        "start": blocks[0].id,
                        "end": blocks[3].id,
                        "title": "Definizione di derivata",
                        "kind": "definition",
                    },
                    {
                        "start": blocks[4].id,
                        "end": blocks[5].id,
                        "title": "Teorema di Rolle",
                        "kind": "theorem",
                    },
                ],
            }
        ]
    }
    provider = MockProvider(text=json.dumps(payload))
    plan, responses = plan_auto(
        provider=provider,
        config=AppConfig(),
        blocks=blocks,
        subject="Analisi",
        events=EventWriter(json_mode=True, quiet=True),
    )
    assert validate_plan(plan, blocks) == []
    assert len(responses) == 1
    assert plan.notes[0].kind.value == "definition"
    assert plan.notes[0].path.startswith("Capitolo/")


def test_generate_links_resolves_anchor_and_selects() -> None:
    source = """# Documento

## Derivate

### Teorema di Rolle

Sia f continua.

### Applicazione

Per il teorema di Rolle esiste c con f'(c)=0.
"""
    blocks = segment_markdown(source).blocks
    plan = build_schema_plan(source=source, blocks=blocks, subject="Analisi")
    target = next(note for note in plan.notes if note.title == "Teorema di Rolle")
    source_note = next(note for note in plan.notes if note.title == "Applicazione")
    block = next(block for block in blocks if "Per il teorema di Rolle" in block.text)

    def text_response(*, model: str, system: str, user: str) -> str:
        if "Source note: Applicazione" in user:
            return json.dumps(
                {
                    "links": [
                        {
                            "block": block.id,
                            "anchor": "teorema di Rolle",
                            "target": target.id,
                            "kind": "theorem_used",
                            "priority": 1,
                            "reason": "usato",
                        }
                    ]
                }
            )
        return '{"links": []}'

    proposals, responses = generate_links(
        provider=MockProvider(text=text_response),
        config=AppConfig(),
        plan=plan,
        blocks={item.id: item for item in blocks},
        source=source,
        events=EventWriter(json_mode=True, quiet=True),
    )
    assert responses
    assert len(proposals) == 1
    assert proposals[0].status == "selected"
    assert proposals[0].anchor == "teorema di Rolle"
    assert proposals[0].target_note == target.id
    assert source_note.kind is NoteKind.section


def test_long_notes_are_split_by_block_boundaries() -> None:
    source = "# Documento\n\n" + "\n\n".join(
        f"Paragrafo numero {index} con un po' di testo." for index in range(95)
    )
    blocks = segment_markdown(source).blocks
    chunks = _chunk_note_blocks(blocks, 40)
    assert len(chunks) >= 3
    assert all(len(chunk) <= 40 for chunk in chunks)
    assert [block.id for chunk in chunks for block in chunk] == [block.id for block in blocks]
