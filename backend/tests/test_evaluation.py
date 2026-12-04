"""Benchmark integrity and scoring boundaries, without provider calls."""

from contextlib import contextmanager
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.evaluation import load_questions, summarize_results
from scripts import evaluate_retrieval as cli


DATA = Path(__file__).resolve().parents[2] / "data" / "processed"


def test_expanded_benchmark_preserves_baseline_and_every_source_anchor():
    original = load_questions(DATA / "consumer_protection_2019.questions.jsonl")
    expanded = load_questions(DATA / "consumer_protection_2019.questions-expanded.jsonl")
    assert len(expanded) == 32
    assert {category: sum(q.get("category") == category for q in expanded)
            for category in ("baseline", "paraphrase", "scenario", "unsupported")} == {
                "baseline": 8, "paraphrase": 8, "scenario": 8, "unsupported": 8}
    for old, new in zip(original, expanded[:8], strict=True):
        assert all(new[key] == value for key, value in old.items())
    sections = {row["section_id"]: row for row in map(json.loads,
                (DATA / "consumer_protection_2019.sections.jsonl").read_text(encoding="utf-8").splitlines())}
    audit = json.loads((DATA.parent / "reports" / "consumer_protection_2019.label-review.json").read_text(encoding="utf-8"))
    targets = set()
    for review in audit["section_reviews"]:
        section = sections[review["section_id"]]
        assert section["source"]["sha256"] == review["source_sha256"]
        assert section["page_records_sha256"] == review["page_records_sha256"]
        assert section["page_spans"] == review["page_spans"]
        assert all(anchor in " ".join(section["text"].split()) for anchor in review["text_anchors"])
        targets.add((section["source"]["document_id"], section["section_number"]))
    assert all((target["document_id"], target["section_number"]) in targets
               for q in expanded for target in q["expected_evidence"])
    assert all(q["label_status"] == "provisional" for q in expanded)


@pytest.mark.parametrize("changes", [
    {"expected_behavior": "retrieve"},
    {"expected_behavior": "unknown"},
    {"reason": ""},
    {"expected_evidence": [{"document_id": "act", "section_number": 2}]},
    {"expected_evidence": [None]},
    {"category": []},
])
def test_unsupported_labels_cannot_silently_become_scored_targets(tmp_path, changes):
    row = {"id": "unsupported", "question": "Unanswerable?", "label_status": "provisional",
           "expected_behavior": "abstain", "expected_evidence": [], "reason": "Not in corpus."}
    row.update(changes)
    path = tmp_path / "questions.jsonl"
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(RetrievalError):
        load_questions(path)


def test_unsupported_queries_are_excluded_without_claiming_abstention_success():
    unsupported = {"expected_behavior": "abstain", "recall_at_k": None, "reciprocal_rank_at_k": None}
    scored = {"expected_behavior": "retrieve", "recall_at_k": 0.5, "reciprocal_rank_at_k": 1.0}
    summary = summarize_results([scored, unsupported])
    assert summary["scored_questions"] == 1
    assert summary["mean_recall_at_k"] == 0.5
    assert summary["mrr_at_k"] == 1.0
    assert summary["abstention_accuracy"] is None
    assert summarize_results([unsupported])["mean_recall_at_k"] is None
    assert summarize_results([])["mrr_at_k"] is None


def prepare_cli(monkeypatch, tmp_path, *, target_present=True):
    rows = [{"id": "supported", "question": "Find the fictional section.", "label_status": "provisional",
             "expected_evidence": [{"document_id": "act", "section_number": 2}]},
            {"id": "unsupported", "question": "Unrelated request.", "label_status": "provisional",
             "category": "unsupported", "expected_behavior": "abstain", "expected_evidence": [],
             "reason": "Not covered."}]
    path = tmp_path / "questions.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    calls = []

    @contextmanager
    def connect(_):
        yield SimpleNamespace(execute=lambda *args: SimpleNamespace(
            fetchall=lambda: [("act", 2)] if target_present else []))

    class Embedder:
        def __init__(self, key):
            pass

        def embed(self, texts, spec):
            calls.extend(texts)
            return [[1.0]]

    monkeypatch.setattr(cli, "connect_database", connect)
    monkeypatch.setattr(cli, "register_types", lambda connection: None)
    monkeypatch.setattr(cli, "require_ready", lambda *args: None)
    monkeypatch.setattr(cli, "OpenAIEmbedder", Embedder)
    monkeypatch.setattr(cli, "search_exact", lambda *args, **kwargs: SimpleNamespace(
        parent_sections=({},), matches=(SimpleNamespace(chunk={"source": {"document_id": "act"},
            "section_number": 2, "chunk_id": "chunk-2", "text": "Fictional evidence"}, similarity=0.9),)))
    output = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["evaluate_retrieval", "--questions", str(path), "--corpus-id", "snapshot",
                                      "--live", "--allow-provisional", "--output", str(output)])
    return output, calls


def test_cli_saves_rankings_but_does_not_score_unsupported_as_correct(monkeypatch, tmp_path, capsys):
    output, calls = prepare_cli(monkeypatch, tmp_path)
    cli.main()
    report = json.loads(output.read_text(encoding="utf-8"))
    assert json.loads(capsys.readouterr().out) == report
    assert len(calls) == report["query_embedding_requests"] == 2
    assert report["mean_recall_at_k"] == 1.0
    assert report["scored_questions"] == 1
    assert report["results"][1]["recall_at_k"] is None
    assert report["results"][1]["matches"][0]["section_number"] == 2
    assert report["by_category"]["unsupported"]["abstention_accuracy"] is None
    assert len(report["questions_sha256"]) == 64
    with pytest.raises(SystemExit):
        cli.main()
    assert len(calls) == 2  # Existing report rejected before another paid call.


def test_missing_target_fails_before_provider_calls(monkeypatch, tmp_path):
    output, calls = prepare_cli(monkeypatch, tmp_path, target_present=False)
    with pytest.raises(SystemExit):
        cli.main()
    assert calls == []
    assert not output.exists()


def test_preflight_needs_neither_database_nor_key(monkeypatch, tmp_path, capsys):
    output, calls = prepare_cli(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", [arg for arg in sys.argv if arg not in {"--live", "--allow-provisional"}])
    monkeypatch.setattr(cli, "connect_database", lambda _: pytest.fail("Preflight accessed database"))
    cli.main()
    report = json.loads(capsys.readouterr().out)
    assert report["unsupported_questions"] == 1
    assert report["evaluation_run"] is False
    assert calls == []
    assert not output.exists()
