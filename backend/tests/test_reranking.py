"""Reranking invariants without model downloads or optional dependencies."""

from dataclasses import asdict, replace
from contextlib import nullcontext
import json
import sys
from types import SimpleNamespace

import pytest

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.reranking import LocalReranker, rerank
from backend.retrieval.search import Match, SearchResult
from scripts import evaluate_reranker


def candidates(corpus):
    chunks = [asdict(c) for c in corpus.chunks[:2]]
    return SearchResult((corpus.corpus_id,), "synthetic-test", "test",
                        tuple(Match(corpus.corpus_id, c, 0.9 - i / 10) for i, c in enumerate(chunks)),
                        tuple(asdict(s) for s in corpus.sections), ("source_version_unverified",))


def test_reranking_reorders_without_altering_evidence_and_keeps_ties(retrieval_corpus):
    vector = candidates(retrieval_corpus)
    class Scorer:
        def score(self, question, text):
            assert question == "rights?"
            return (10.0 if text == vector.matches[1].chunk["text"] else -1.0), 3
    result = rerank("rights?", vector, Scorer())
    assert [m.vector_rank for m in result.matches] == [2, 1]
    assert result.matches[0].cosine_similarity == vector.matches[1].similarity
    assert result.matches[0].window_count == 3
    assert {m.chunk["chunk_id"] for m in result.matches} == {m.chunk["chunk_id"] for m in vector.matches}
    parents = {p["section_id"]: p for p in vector.parent_sections}
    assert all(p == parents[p["section_id"]] for p in result.parent_sections)
    assert "source_version_unverified" in result.warnings
    Scorer.score = lambda self, question, text: (0.0, 1)
    assert [m.vector_rank for m in rerank("rights?", vector, Scorer()).matches] == [1, 2]


@pytest.mark.parametrize("score,windows", [(float("nan"), 1), (float("inf"), 1), (1.0, 0)])
def test_bad_model_scores_fail_closed(retrieval_corpus, score, windows):
    class Scorer:
        def score(self, *args):
            return score, windows
    with pytest.raises(RetrievalError, match="invalid"):
        rerank("rights?", candidates(retrieval_corpus), Scorer())


def test_missing_parents_duplicate_and_out_of_scope_candidates_are_rejected(retrieval_corpus):
    vector = candidates(retrieval_corpus)
    class Scorer:
        def score(self, *args):
            return 1.0, 1
    for changed in (replace(vector, parent_sections=()), replace(vector, corpus_ids=("other",)),
                    replace(vector, matches=(vector.matches[0], vector.matches[0]))):
        with pytest.raises(RetrievalError, match="unique, scoped"):
            rerank("rights?", changed, Scorer())


def test_preflight_does_not_load_or_download_model(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["evaluate_reranker"])
    monkeypatch.setattr(evaluate_reranker, "LocalReranker", lambda *a, **kw: pytest.fail("Model loaded"))
    evaluate_reranker.main()
    result = json.loads(capsys.readouterr().out)
    assert result["questions"] == 32 and result["preflight_passed"]
    assert not result["model_loaded"] and not result["paid_api_calls"]


def test_all_overflow_windows_are_scored_including_tail_across_batches():
    seen = []
    class Tokenizer:
        model_input_names = ["input_ids", "attention_mask"]
        def encode(self, question, **kwargs):
            return [1] * (129 if question == "too long" else 5)
        def __call__(self, question, text, **kwargs):
            assert kwargs == dict(truncation="only_second", max_length=512, stride=64,
                                  return_overflowing_tokens=True, padding=False)
            return {"input_ids": [[i] for i in range(12)], "attention_mask": [[1]] * 12,
                    "overflow_to_sample_mapping": [0] * 12}
        def pad(self, features, **kwargs):
            assert all(set(f) == {"input_ids", "attention_mask"} for f in features)
            return {"ids": [f["input_ids"][0] for f in features]}
    class Logits:
        ndim = 2
        def __init__(self, scores):
            self.scores, self.shape = scores, (len(scores), 1)
        def __getitem__(self, key):
            return SimpleNamespace(tolist=lambda: self.scores)
    def model(ids):
        seen.extend(ids)
        return SimpleNamespace(logits=Logits([float(i) for i in ids]))
    scorer = object.__new__(LocalReranker)
    scorer.tokenizer, scorer.model = Tokenizer(), model
    scorer.torch = SimpleNamespace(inference_mode=nullcontext)
    assert scorer.score("question", "long legal text") == (11.0, 12)
    assert seen == list(range(12))
    with pytest.raises(RetrievalError, match="128 tokens"):
        scorer.score("too long", "text")


def test_benchmark_hash_mismatch_fails_before_model_load(tmp_path, monkeypatch):
    report = json.loads(evaluate_reranker.Path(
        "data/processed/consumer_protection_2019.retrieval-expanded.json").read_text(encoding="utf-8"))
    report["questions_sha256"] = "wrong"
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["evaluate_reranker", "--report", str(path)])
    monkeypatch.setattr(evaluate_reranker, "LocalReranker", lambda *a, **kw: pytest.fail("Model loaded"))
    with pytest.raises(SystemExit, match="1"):
        evaluate_reranker.main()
