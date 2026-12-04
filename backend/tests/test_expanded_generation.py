"""Expanded replay integrity, no-call preflight and honest metric denominators."""

import json
from pathlib import Path

import pytest

from backend.generation.answers import GenerationError
from backend.generation.openai_provider import OpenAISettings
from backend.retrieval.corpus import load_corpus
from scripts import evaluate_generation_expanded as expanded


def test_all_32_cases_preflight_without_provider_client(monkeypatch, tmp_path, capsys):
    output = tmp_path / "preflight.json"
    monkeypatch.setattr("sys.argv", ["expanded", "--output", str(output)])
    monkeypatch.setattr(expanded, "OpenAIGenerator", lambda *a: pytest.fail("Preflight constructed provider"))
    expanded.main()
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["summary"] == {"preflight_passed": 32}
    assert report["attempted_generation_requests"] == 0 and not report["paid_api_calls"]
    assert sum(row["expected_status"] == "insufficient_evidence" for row in report["cases"]) == 8
    assert all(row["expected_sections_present"] for row in report["cases"] if row["expected_evidence"])
    assert all(row["top_k"] == 5 for row in report["cases"])


def test_mismatched_question_hash_is_rejected_before_generation(tmp_path):
    base = "data/processed/consumer_protection_2019"
    corpus = load_corpus(Path(base + ".pages.jsonl"), Path(base + ".sections.jsonl"), Path(base + ".chunks.jsonl"))
    report = json.loads(Path("data/reports/consumer_protection_2019.retrieval-expanded.json").read_text(encoding="utf-8"))
    report["questions_sha256"] = "tampered"
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(GenerationError, match="hash"):
        expanded.prepare_cases(Path(base + ".questions-expanded.jsonl"), path, corpus, OpenAISettings())


def test_errors_are_not_successful_abstentions_or_dropped_from_denominator():
    rows = [{"expected_behavior": "abstain", "error": "timeout", "elapsed_seconds": 1},
            {"expected_behavior": "abstain", "result": {}, "observed_status": "insufficient_evidence",
             "status_matches_expectation": True, "elapsed_seconds": 2}]
    result = expanded.summarize(rows)
    assert result["validated_answers"] == 1 and result["errors"] == 1
    assert result["unsupported_abstention_rate_over_all_unsupported"] == 0.5
    assert result["status_agreement_over_all_questions"] == 0.5


def test_diagnostic_capture_is_unvalidated_and_not_printed(monkeypatch, tmp_path, capsys):
    output = tmp_path / "diagnostic.json"
    monkeypatch.setattr("sys.argv", ["expanded", "--diagnostic-case", "complaint", "--live",
                                      "--allow-provisional", "--output", str(output)])
    monkeypatch.setattr(expanded, "prepare_cases", lambda *a: [({"id": "complaint", "question": "Public test?",
        "category": "baseline", "expected_behavior": "retrieve", "expected_status": "answered",
        "label_status": "provisional"}, ())])
    class FakeGenerator:
        last_usage = None
        last_rejected_output = "UNVALIDATED_TEST_OUTPUT"
        def __init__(self, settings, api_key, *, capture_rejected_output=False):
            assert capture_rejected_output is True
        def generate(self, *a):
            raise GenerationError("A supporting quote does not match its cited section.")
    # main records corpus_id; the rest of the corpus is unused in this boundary test.
    from types import SimpleNamespace
    monkeypatch.setattr(expanded, "load_corpus", lambda *a: SimpleNamespace(corpus_id="test"))
    monkeypatch.setattr(expanded, "OpenAIGenerator", FakeGenerator)
    expanded.main()
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["cases"][0]["rejected_output_unvalidated"] == "UNVALIDATED_TEST_OUTPUT"
    assert "result" not in report["cases"][0]
    assert report["summary"]["errors"] == 1 and report["summary"]["validated_answers"] == 0
    assert "UNVALIDATED_TEST_OUTPUT" not in capsys.readouterr().out


def test_diagnostic_capture_rejects_nonpublic_dataset(monkeypatch, tmp_path):
    path = tmp_path / "custom.jsonl"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["expanded", "--diagnostic-case", "complaint", "--questions", str(path)])
    monkeypatch.setattr(expanded, "load_corpus", lambda *a: None)
    monkeypatch.setattr(expanded, "prepare_cases", lambda *a: [])
    monkeypatch.setattr(expanded, "OpenAIGenerator", lambda *a, **kw: pytest.fail("Invalid dataset constructed client"))
    with pytest.raises(SystemExit) as exc:
        expanded.main()
    assert exc.value.code == 1
