
from __future__ import annotations

from pathlib import Path

from retrieval.chunking import chunk_section
from retrieval.embeddings import LocalEmbedder
from retrieval.hybrid_search import RankedId, reciprocal_rank_fusion
from retrieval.reranker import lexical_cross_score, rerank
from retrieval.vector_search import FaissPassageIndex


def test_chunking_creates_stable_overlapping_anchors():
    text = ("Revenue increased because of Services growth. " * 80).strip()
    drafts = chunk_section(
        filing_id=1,
        section="mda",
        item="7",
        text=text,
        target_chars=300,
        overlap_chars=50,
        min_chars=40,
    )
    assert len(drafts) >= 2
    assert drafts[0].source_anchor.startswith("filing:1|section:mda|")
    assert drafts[0].end_offset > drafts[0].start_offset
    assert drafts[1].start_offset < drafts[0].end_offset


def test_rrf_and_rerank_are_deterministic():
    fused = reciprocal_rank_fusion(
        [
            [RankedId(1, 1), RankedId(2, 2), RankedId(3, 3)],
            [RankedId(2, 1), RankedId(3, 2), RankedId(4, 3)],
        ],
        k=60,
        limit=3,
    )
    assert [hit.passage_id for hit in fused] == [2, 3, 1]
    assert lexical_cross_score("revenue growth services", "Services revenue growth was strong") > 0
    ranked = rerank(
        "revenue growth",
        {1: "unrelated legal text", 2: "revenue growth accelerated"},
        [1, 2],
        top_k=1,
    )
    assert ranked[0].passage_id == 2


def test_faiss_style_round_trip(tmp_path: Path):
    embedder = LocalEmbedder(dim=64)
    texts = [
        "Apple risk factors include supply chain concentration.",
        "Microsoft cloud revenue grew in Azure.",
        "Legal proceedings were immaterial.",
    ]
    embedder.fit(texts)
    vectors = embedder.encode(texts)
    index = FaissPassageIndex.build(vectors, [10, 20, 30])
    index.save(tmp_path, "passages.faiss", "passages_meta.json")
    embedder.save(tmp_path)

    loaded_index = FaissPassageIndex.load(tmp_path, "passages.faiss", "passages_meta.json")
    loaded_embedder = LocalEmbedder.load(tmp_path)
    hits = loaded_index.search(loaded_embedder.encode(["Azure cloud revenue"])[0], top_k=1)
    assert hits[0].passage_id == 20


def test_live_hybrid_search_returns_provenance(seeded_session):
    import pytest
    from retrieval.search import clear_asset_cache, search_disclosures

    root = Path(__file__).resolve().parents[1]
    if not (root / "data" / "processed" / "faiss" / "passages.faiss").exists():
        pytest.skip("FAISS index has not been built yet")

    clear_asset_cache()
    result = search_disclosures(
        seeded_session,
        "What risks does Apple disclose about supply chain?",
        companies=["AAPL"],
        sections=["risk_factors"],
        top_k=3,
    )
    assert result.passages
    top = result.passages[0]
    assert top.ticker == "AAPL"
    assert top.section == "risk_factors"
    assert top.accession
    assert top.source_anchor
    assert top.source_url
