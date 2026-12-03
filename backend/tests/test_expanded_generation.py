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
    report = json.loads(Path(base + ".retrieval-expanded.json").read_text(encoding="utf-8"))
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
