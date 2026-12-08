from __future__ import annotations

from logos.blocks import segment_markdown
from logos.config import LinkSettings
from logos.links import (
    apply_links,
    build_linkable_mask,
    is_precise_anchor,
    resolve_anchor,
    resolve_link_proposal,
    select_links,
)
from logos.models import BlockType, LinkKind, LinkProposal, NoteKind


def _block(text: str, block_type: BlockType = BlockType.paragraph):
    blocks = segment_markdown(f"# T\n\n{text}\n").blocks
    block = blocks[-1]
    assert block.type is block_type
    return block


def test_mask_blocks_code_math_and_headings() -> None:
    block = _block("Testo con `codice`, $x^2$ e [[Nota|link]] e **grassetto**.")
    mask = build_linkable_mask(block.text, block.type)
    assert not any(mask[block.text.index("codice") : block.text.index("codice") + 6])
    assert not any(mask[block.text.index("$x^2$") : block.text.index("$x^2$") + 5])
    assert not any(mask[block.text.index("[[Nota") : block.text.index("]]") + 2])
    start = block.text.index("grassetto")
    assert all(mask[start : start + len("grassetto")])


def test_resolve_anchor_requires_linkable_text() -> None:
    block = _block("Il teorema di Rolle è importante.")
    settings = LinkSettings()
    assert resolve_anchor(block, "teorema di Rolle", settings) is not None
    assert resolve_anchor(block, "codice", settings) is None


def test_precise_anchor_rejects_generic_single_words() -> None:
    settings = LinkSettings()
    assert not is_precise_anchor(
        "funzione",
        target_title="Funzione",
        target_aliases=["Funzione"],
        target_kind=NoteKind.definition,
        link_kind=LinkKind.definition,
        settings=settings,
    )
    assert is_precise_anchor(
        "teorema di Rolle",
        target_title="Teorema di Rolle sulla Presenza di Tangenti Orizzontali",
        target_aliases=["Teorema di Rolle"],
        target_kind=NoteKind.theorem,
        link_kind=LinkKind.theorem_used,
        settings=settings,
    )


def test_link_selection_deduplicates_and_respects_limits() -> None:
    source = "# T\n\n## A\n\nUsa il teorema di Rolle e il teorema di Rolle.\n\n## B\n\nTeorema di Rolle.\n"
    blocks_list = segment_markdown(source).blocks
    blocks = {block.id: block for block in blocks_list}
    notes = {
        "N1": __import__("logos.models", fromlist=["Note"]).Note(
            id="N1",
            title="A",
            path="A.md",
            chapter="",
            start_block=blocks_list[0].id,
            end_block=blocks_list[-1].id,
            block_ids=[b.id for b in blocks_list],
        ),
        "N2": __import__("logos.models", fromlist=["Note"]).Note(
            id="N2",
            title="Teorema di Rolle",
            path="T.md",
            chapter="",
            kind=NoteKind.theorem,
            aliases=["Teorema di Rolle", "Rolle"],
            start_block="B0001",
            end_block="B0001",
            block_ids=["B0001"],
        ),
    }
    proposals = [
        LinkProposal(
            id="L1",
            source_note="N1",
            block_id=blocks_list[2].id,
            query="teorema di Rolle",
            anchor="",
            target_note="N2",
            kind=LinkKind.theorem_used,
        ),
        LinkProposal(
            id="L2",
            source_note="N1",
            block_id=blocks_list[4].id,
            query="teorema di Rolle",
            anchor="",
            target_note="N2",
            kind=LinkKind.theorem_used,
        ),
    ]
    for proposal in proposals:
        block = blocks[proposal.block_id]
        resolve_link_proposal(
            proposal,
            block,
            target_title=notes["N2"].title,
            target_aliases=notes["N2"].aliases,
            target_kind=notes["N2"].kind,
            settings=LinkSettings(),
        )
    selected = select_links(proposals, blocks_list and blocks, notes, LinkSettings())
    assert len(selected) == 1
    assert selected[0].start is not None


def test_apply_links_preserves_source() -> None:
    source = "# T\n\nIl teorema di Rolle è importante.\n"
    blocks_list = segment_markdown(source).blocks
    blocks = {block.id: block for block in blocks_list}
    block = blocks_list[-1]
    proposal = LinkProposal(
        id="L1",
        source_note="N1",
        block_id=block.id,
        query="teorema di Rolle",
        anchor="",
        target_note="N2",
        target_link="Teorema di Rolle",
        kind=LinkKind.theorem_used,
    )
    resolved = resolve_link_proposal(
        proposal,
        block,
        target_title="Teorema di Rolle",
        target_aliases=["Teorema di Rolle"],
        target_kind=NoteKind.theorem,
        settings=LinkSettings(),
    )
    assert resolved.start is not None
    resolved.status = "selected"
    body, body_start = source[block.start : block.end], block.start
    rendered = apply_links(body, body_start=body_start, blocks=blocks, links=[resolved])
    assert rendered == "Il [[Teorema di Rolle|teorema di Rolle]] è importante.\n"
    assert rendered.replace("[[Teorema di Rolle|teorema di Rolle]]", "teorema di Rolle") == body
