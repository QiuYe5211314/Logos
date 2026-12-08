from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from logos.blocks import segment_markdown
from logos.config import LinkSettings
from logos.links import apply_links, resolve_anchor
from logos.models import Job, LinkKind, LinkProposal
from logos.organize import build_schema_plan
from logos.render import render_plan, verify_rendered


def _doc(paragraphs: list[str], chapter_count: int = 3) -> str:
    parts = ["# Documento"]
    for index, text in enumerate(paragraphs):
        chapter = index % max(1, chapter_count)
        parts.append(f"## Capitolo {chapter}")
        parts.append(f"### Sezione {index}")
        parts.append(text)
    return "\n\n".join(parts) + "\n"


@settings(max_examples=40, deadline=None)
@given(
    st.lists(
        st.text(alphabet="abcdefghijklmnopqrstuvwxyz ", min_size=1, max_size=60),
        min_size=1,
        max_size=8,
    )
)
def test_random_markdown_partition_never_loses_text(paragraphs: list[str]) -> None:
    source = _doc(paragraphs)
    blocks = segment_markdown(source).blocks
    plan = build_schema_plan(source=source, blocks=blocks, subject="Test")
    job = Job(
        id="J",
        source_path="x.md",
        source_format="markdown",
        source_hash="h",
        vault="/tmp/v",
        subject="Test",
    )
    rendered = render_plan(source=source, plan=plan, blocks={b.id: b for b in blocks}, links=[], job=job)
    report = verify_rendered(
        source=source,
        plan=plan,
        blocks={b.id: b for b in blocks},
        links=[],
        rendered=rendered,
    )
    assert report.ok, report.errors
    assert sum(len(note.block_ids) for note in plan.notes) == len(blocks)


@settings(max_examples=80, deadline=None)
@given(
    prefix=st.text(alphabet="abcdefghijklmnopqrstuvwxyz ", max_size=40),
    suffix=st.text(alphabet="abcdefghijklmnopqrstuvwxyz ", max_size=40),
)
def test_link_wrapping_is_reversible(prefix: str, suffix: str) -> None:
    body = f"{prefix} teorema di Rolle {suffix}".strip() + "\n"
    source = f"# T\n\n{body}"
    block = segment_markdown(source).blocks[-1]
    resolved = resolve_anchor(block, "teorema di Rolle", LinkSettings())
    assert resolved is not None
    start, end, exact = resolved
    proposal = LinkProposal(
        id="L",
        source_note="N1",
        block_id=block.id,
        query="teorema di Rolle",
        anchor=exact,
        target_note="N2",
        target_link="Teorema di Rolle",
        kind=LinkKind.theorem_used,
        start=start,
        end=end,
        status="selected",
    )
    rendered = apply_links(
        block.text,
        body_start=block.start,
        blocks={block.id: block},
        links=[proposal],
    )
    assert f"[[Teorema di Rolle|{exact}]]" in rendered
    restored = rendered.replace(f"[[Teorema di Rolle|{exact}]]", exact)
    assert restored == block.text
