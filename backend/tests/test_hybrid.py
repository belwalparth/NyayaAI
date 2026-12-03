"""Fusion behavior and direct-reference parsing; no model/provider requests."""

from dataclasses import asdict
import json
import sys

import pytest

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.hybrid import KeywordHit, explicit_sections, fuse_rankings
from backend.retrieval.search import Match, SearchResult
from scripts import evaluate_hybrid, search_corpus


@pytest.mark.parametrize("question,expected", [("Show section 35", (35,)), ("section 69(2)", (69,)),
    ("Compare sections 84 and 87", (84, 87)), ("SECTIONS 35, 37 & 69", (35, 37, 69)),
    ("section 35 and section 69", (35, 69)), ("I waited 69 days and paid 35 rupees in 2019", ()),
    ("section 12345", ())])
def test_only_explicit_section_numbers_are_routed(question, expected):
    assert explicit_sections(question) == expected


def test_ranges_and_zero_are_not_silently_treated_as_one_section():
    with pytest.raises(RetrievalError, match="ranges"):
        explicit_sections("Explain sections 84-87")
    with pytest.raises(RetrievalError, match="positive"):
        explicit_sections("Show section 0")


def test_rrf_agreement_duplicates_ties_and_complete_parents(retrieval_corpus):
    chunks = [asdict(c) for c in retrieval_corpus.chunks]
    parents = {s.section_id: asdict(s) for s in retrieval_corpus.sections}
    a, b = chunks[:2]
    vector = SearchResult((retrieval_corpus.corpus_id,), "synthetic-test", "test", (
        Match(retrieval_corpus.corpus_id, a, 0.9), Match(retrieval_corpus.corpus_id, b, 0.8)),
        tuple(parents.values()), ())
    keyword = KeywordHit(retrieval_corpus.corpus_id, json.loads(json.dumps(b)), parents[b["parent_section_id"]], 0.1)
    result = fuse_rankings(vector, (keyword, keyword), top_k=2)
    assert result.matches[0].chunk["chunk_id"] == b["chunk_id"]
    assert result.matches[0].rrf_score == pytest.approx(1 / 62 + 1 / 61)
    assert result.matches[0].cosine_similarity == 0.8
    assert result.matches[0].vector_rank == 2 and result.matches[0].keyword_rank == 1
    assert all(p == parents[p["section_id"]] for p in result.parent_sections)
    assert [m.chunk for m in fuse_rankings(vector, (), top_k=2).matches] == [a, b]
    outsider = KeywordHit("other-snapshot", b, parents[b["parent_section_id"]], 1)
    with pytest.raises(RetrievalError, match="snapshots"):
        fuse_rankings(vector, (outsider,))
    changed = KeywordHit(retrieval_corpus.corpus_id, {**b, "text": "tampered"}, parents[b["parent_section_id"]], 1)
    with pytest.raises(RetrievalError, match="source text"):
        fuse_rankings(vector, (changed,))


def test_direct_lookup_cli_does_not_construct_embedder(monkeypatch, capsys):
    from contextlib import nullcontext
    monkeypatch.setattr(sys, "argv", ["search", "--corpus-id", "c", "--retrieval", "hybrid"])
    import io
    monkeypatch.setattr(sys, "stdin", io.StringIO("Show section 35\n"))
    monkeypatch.setattr(search_corpus, "connect_database", lambda *a: nullcontext(None))
    monkeypatch.setattr(search_corpus, "register_types", lambda *a: None)
    monkeypatch.setattr(search_corpus, "OpenAIEmbedder", lambda *a: pytest.fail("Direct lookup contacted embeddings"))
    from backend.retrieval.hybrid import HybridResult
    monkeypatch.setattr(search_corpus, "search_hybrid", lambda *a, **kw: HybridResult(("c",), "local", "section-number", "section_lookup", (), (), ()))
    search_corpus.main()
    assert '"retrieval_mode": "section_lookup"' in capsys.readouterr().out


def test_replay_preflight_never_connects_to_database(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["evaluate_hybrid"])
    monkeypatch.setattr(evaluate_hybrid, "connect_database", lambda *a, **kw: pytest.fail("Preflight connected DB"))
    evaluate_hybrid.main()
    assert '"paid_api_calls": false' in capsys.readouterr().out
