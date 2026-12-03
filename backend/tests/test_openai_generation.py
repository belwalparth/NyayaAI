"""Offline provider boundary checks; never call the API."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from backend.generation.answers import LIMITATION_NOTICES, Evidence, GenerationError
from backend.generation.ollama import OllamaSettings, prepare_request
from backend.generation.openai_provider import OpenAIGenerator, OpenAISettings, prepare_openai_request
from backend.generation.spans import SPAN_PROMPT_VERSION, make_source_spans
from scripts import evaluate_generation
from scripts.compare_generation import compare_reports


@pytest.fixture
def evidence():
    return (Evidence("E1", "s1", "A fictional source with a material condition.", {}, 1, [], []),)


def test_openai_preserves_full_evidence_and_uses_span_selection(evidence):
    payload = prepare_openai_request("A test?", evidence, OpenAISettings())
    supplied = json.loads(payload["input"][1]["content"])["evidence"][0]
    assert "".join(p["text"] for p in supplied["passages"]) == evidence[0].text
    assert "text" not in supplied  # Full text is present once, inside the labelled passages.
    ref_schema = payload["text"]["format"]["schema"]["properties"]["claims"]["items"]["properties"]["evidence"]["items"]
    assert ref_schema["required"] == ["span_id"]
    assert set(ref_schema["properties"]["span_id"]["enum"]) == {s.id for s in make_source_spans(evidence)}
    assert payload["store"] is False
    assert payload["max_output_tokens"] == 900
    assert payload["reasoning"] == {"effort": "none"}


def test_openai_long_parents_are_preserved_with_a_bounded_input_budget(evidence):
    large = (replace(evidence[0], text="x" * 25_000),)
    payload = prepare_openai_request("Test?", large, OpenAISettings())
    assert "".join(p["text"] for p in json.loads(payload["input"][1]["content"])["evidence"][0]["passages"]) == large[0].text
    with pytest.raises(GenerationError, match="context budget"):
        prepare_request("Test?", large, OllamaSettings())
    with pytest.raises(GenerationError, match="OpenAI context budget"):
        prepare_openai_request("Test?", (replace(evidence[0], text="x" * 70_000),), OpenAISettings())


@pytest.mark.parametrize("kind", ["valid", "audit", "unknown-citation", "wrong-quote", "bad-status", "incomplete", "refusal"])
def test_openai_failures_cannot_bypass_shared_validation(evidence, kind):
    answer = {"status": "answered", "claims": [{"text": "A fictional claim.", "evidence": [
        {"span_id": make_source_spans(evidence)[0].id}]}],
        "background": [], "clarifying_questions": [], "limitations": [LIMITATION_NOTICES[0]]}
    if kind == "unknown-citation":
        answer["claims"][0]["evidence"][0]["span_id"] = "unknown:999"
    if kind == "wrong-quote":
        answer["claims"][0]["evidence"][0]["supporting_quote"] = "An invented quotation."
    if kind == "bad-status":
        answer["status"] = "insufficient_evidence"
    response = SimpleNamespace(status="incomplete" if kind == "incomplete" else "completed",
        output_text=json.dumps(answer), model="gpt-6-luna", usage=None,
        output=[SimpleNamespace(content=[SimpleNamespace(type="refusal")])] if kind == "refusal" else [])
    generator = OpenAIGenerator(OpenAISettings(), "fake-test-key")
    calls = []
    def create(**kwargs):
        calls.append(kwargs)
        return response
    generator.client = SimpleNamespace(responses=SimpleNamespace(create=create))
    if kind in {"valid", "audit"}:
        result = generator.generate("A test?", evidence, include_audit=kind == "audit")
        assert result["validation"]["quotes_matched"] is True
        assert result["prompt_version"] == SPAN_PROMPT_VERSION
        assert "supporting_quote" not in json.dumps(result["answer"])
        assert ("audit" in result) == (kind == "audit")
        if kind == "audit":
            assert result["audit"]["answer"]["claims"][0]["evidence"][0]["supporting_quote"] == evidence[0].text
    else:
        with pytest.raises(GenerationError):
            generator.generate("A test?", evidence)
    assert len(calls) == 1


def test_openai_preflight_needs_no_credentials_or_client(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["evaluate_generation", "--provider", "openai"])
    monkeypatch.setattr(evaluate_generation, "OpenAIGenerator", lambda *a: pytest.fail("Preflight constructed client"))
    evaluate_generation.main()
    output = capsys.readouterr().out
    report = json.loads(output[output.index("\n{\n") + 1:])
    assert report["paid_api_calls"] is False
    assert report["attempted_cases"] == 0
    assert len(report["cases"]) == 4  # New explicit safety probes do not expand default paid runs.
    assert all(row["preflight_passed"] for row in report["cases"])


@pytest.mark.parametrize("capture", [False, True])
def test_rejected_output_requires_opt_in_and_is_cleared_between_calls(evidence, capture):
    invalid = json.dumps({"status": "answered", "claims": [{"text": "Test.", "evidence": [
        {"id": "E1", "supporting_quote": "An invented quotation."}]}], "background": [],
        "clarifying_questions": [], "limitations": [LIMITATION_NOTICES[0]]})
    response = SimpleNamespace(status="completed", output_text=invalid, model="gpt-6-luna", usage=None, output=[])
    generator = OpenAIGenerator(OpenAISettings(), "fake-test-key", capture_rejected_output=capture)
    generator.client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kw: response))
    with pytest.raises(GenerationError, match="quote"):
        generator.generate("Test?", evidence)
    assert generator.last_rejected_output == (invalid if capture else None)
    response.output_text = json.dumps({"status": "insufficient_evidence", "claims": [], "background": [],
                                     "clarifying_questions": [], "limitations": [LIMITATION_NOTICES[0]]})
    assert generator.generate("Test?", evidence)["answer"]["status"] == "insufficient_evidence"
    assert generator.last_rejected_output is None


def test_comparison_rejects_changed_questions_and_counts_errors_as_failures():
    from copy import deepcopy
    report = {"corpus_id": "c", "retrieval_report_sha256": "r", "output_schema_version": "2",
              "num_predict": 900, "provider": "test", "model": "test", "cases": [
                  {"case": "unsupported", "question": "Fictional?", "question_id": "q",
                   "expected_status": "insufficient_evidence", "top_k": 1,
                   "synthetic_source_mutation": False, "elapsed_seconds": 1, "error": "timeout"}]}
    compared = compare_reports(report, deepcopy(report))
    assert compared["candidate"]["validated"] == 0
    assert compared["candidate"]["expected_status_matches"] == 0
    changed = deepcopy(report)
    changed["cases"][0]["question"] = "Different?"
    with pytest.raises(ValueError, match="question"):
        compare_reports(report, changed)
    changed = deepcopy(report)
    report["cases"][0]["messages_sha256"] = "original"
    changed["cases"][0]["messages_sha256"] = "changed"
    with pytest.raises(ValueError, match="message hash"):
        compare_reports(report, changed)
