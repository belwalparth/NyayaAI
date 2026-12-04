"""Generation contract and local-provider failures; no live model/API calls."""

from dataclasses import asdict, replace
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.error import URLError
import io
import sys

import pytest

from backend.generation.answers import (
    ANSWER_SCHEMA, LIMITATION_NOTICES, Evidence, GenerationError, constrained_answer_schema, display_result, make_evidence, validate_answer,
)
from backend.generation.ollama import OllamaGenerator, OllamaSettings, prepare_request
from backend.generation.replay import load_replay
from backend.retrieval.search import SearchResult
from scripts import answer_question, evaluate_generation


@pytest.fixture
def evidence():
    return (Evidence("E1", "section-1", "The fictional rule applies only when the stated condition is satisfied.",
                     {"source_url": "https://example.gov.in/act.pdf", "title": "Test Act"}, 1,
                     [{"page_number": 1, "start_char": 0, "end_char": 69}], []),)


@pytest.fixture
def answer():
    return {"status": "answered", "claims": [{"text": "The fictional rule has a condition.", "evidence": [
        {"id": "E1", "supporting_quote": "only when the stated condition is satisfied."}]}],
        "background": [], "clarifying_questions": [], "limitations": [LIMITATION_NOTICES[0]]}


def test_citations_use_trusted_metadata_and_whitespace_normalized_quotes(evidence, answer):
    answer["claims"][0]["evidence"][0]["supporting_quote"] = "only when the stated\ncondition is satisfied."
    checked = validate_answer(json.dumps(answer), evidence)
    displayed = display_result(checked, evidence)
    assert displayed["sources"][0]["source"] == evidence[0].source
    assert displayed["validation"] == {"citation_ids_checked": True, "quotes_matched": True,
                                        "claim_support_verified": False}


@pytest.mark.parametrize("shortened", [
    "The Commission shall refer the matter for mediation when consent is given.",
    "The Commission shall refer the ... matter for mediation when consent is given.",
])
def test_interrupted_source_requires_separate_exact_quotes(evidence, answer, shortened):
    evidence = (replace(evidence[0], text="The Commission shall refer the\nPAGE HEADER\nmatter for mediation when consent is given."),)
    answer["claims"][0]["evidence"] = [{"id": "E1", "supporting_quote": shortened}]
    with pytest.raises(GenerationError, match="quote"):
        validate_answer(json.dumps(answer), evidence)
    answer["claims"][0]["evidence"] = [
        {"id": "E1", "supporting_quote": "The Commission shall refer the"},
        {"id": "E1", "supporting_quote": "matter for mediation when consent is given."}]
    assert validate_answer(json.dumps(answer), evidence)["status"] == "answered"


@pytest.mark.parametrize("mutation", ["unknown-id", "wrong-quote", "short-quote", "missing-citation", "invented-source"])
def test_invalid_citations_are_rejected_before_display(evidence, answer, mutation):
    ref = answer["claims"][0]["evidence"][0]
    if mutation == "unknown-id":
        ref["id"] = "E999"
    elif mutation == "wrong-quote":
        ref["supporting_quote"] = "An invented legal provision."
    elif mutation == "short-quote":
        ref["supporting_quote"] = "The"
    elif mutation == "missing-citation":
        answer["claims"][0]["evidence"] = []
    else:
        ref["source_url"] = "https://invented.invalid"
    with pytest.raises(GenerationError):
        validate_answer(json.dumps(answer), evidence)


def test_matching_quote_is_not_a_semantic_support_check(evidence, answer):
    answer["claims"][0]["text"] = "An unsupported conclusion despite a real quote."
    checked = validate_answer(json.dumps(answer), evidence)
    assert display_result(checked, evidence)["validation"]["claim_support_verified"] is False


@pytest.mark.parametrize("status", ["answered", "needs_clarification", "insufficient_evidence"])
def test_background_is_cited_and_rendered_for_every_status(evidence, answer, status):
    answer["background"] = answer["claims"]
    answer["status"] = status
    if status != "answered":
        answer["claims"] = []
    if status == "needs_clarification":
        answer["clarifying_questions"] = ["Which material facts apply?"]
    checked = validate_answer(json.dumps(answer), evidence)
    rendered = display_result(checked, evidence)
    assert [source["id"] for source in rendered["sources"]] == ["E1"]
    assert rendered["sources"][0]["source"]["source_url"] == "https://example.gov.in/act.pdf"


@pytest.mark.parametrize("mutation", ["unknown-id", "wrong-quote", "uncited", "too-many", "wrong-shape"])
def test_background_cannot_bypass_citation_checks(evidence, answer, mutation):
    answer["background"] = deepcopy(answer["claims"])
    if mutation == "unknown-id":
        answer["background"][0]["evidence"][0]["id"] = "E999"
    elif mutation == "wrong-quote":
        answer["background"][0]["evidence"][0]["supporting_quote"] = "An invented legal provision."
    elif mutation == "uncited":
        answer["background"][0]["evidence"] = []
    elif mutation == "too-many":
        answer["background"] *= 3
    else:
        answer["background"] = "Uncited background text."
    with pytest.raises(GenerationError):
        validate_answer(json.dumps(answer), evidence)


def test_free_text_limitations_cannot_hide_uncited_legal_statements(evidence, answer):
    answer["limitations"] = ["Complaints must be filed within two years (E1)."]
    with pytest.raises(GenerationError, match="coverage notices"):
        validate_answer(json.dumps(answer), evidence)


def test_old_contract_is_not_silently_accepted(evidence, answer):
    del answer["background"]
    with pytest.raises(GenerationError):
        validate_answer(json.dumps(answer), evidence)


@pytest.mark.parametrize("content", ["not json", "[]", "{}", '{"status":"answered","status":"answered"}',
                                      '{"status":null}', '"text"'])
def test_bad_json_shapes_never_become_an_answer(evidence, content):
    with pytest.raises(GenerationError):
        validate_answer(content, evidence)


@pytest.mark.parametrize("status,claims,questions,valid", [
    ("answered", True, False, True), ("answered", False, False, False),
    ("answered", True, True, False), ("needs_clarification", False, True, True),
    ("needs_clarification", True, True, False), ("needs_clarification", False, False, False),
    ("insufficient_evidence", False, False, True), ("insufficient_evidence", True, False, False),
    ("insufficient_evidence", False, True, False), ("unknown", False, False, False),
])
def test_answer_status_contract(evidence, answer, status, claims, questions, valid):
    answer["status"] = status
    if not claims:
        answer["claims"] = []
    answer["clarifying_questions"] = ["Which material fact applies?"] if questions else []
    if valid:
        validate_answer(json.dumps(answer), evidence)
    else:
        with pytest.raises(GenerationError):
            validate_answer(json.dumps(answer), evidence)


def test_parent_expansion_keeps_complete_text_and_deduplicates(retrieval_corpus):
    parent = asdict(retrieval_corpus.sections[1])
    result = SearchResult((retrieval_corpus.corpus_id,), "openai", "text-embedding-3-small", (),
                          (parent, parent), ())
    evidence = make_evidence(result)
    assert len(evidence) == 1
    assert evidence[0].text == parent["text"]


@pytest.mark.parametrize("base_url", ["https://external.example", "http://external.example", "http://user:pass@localhost:11434",
                                       "http://localhost:11434/path", "http://localhost:11434?query=1"])
def test_ollama_endpoint_cannot_send_data_to_an_external_provider(base_url):
    with pytest.raises(GenerationError):
        OllamaSettings(base_url=base_url)


def test_request_is_local_structured_nonstreaming_and_rejects_excess_context(evidence):
    settings = OllamaSettings()
    payload = prepare_request("A fictional question", evidence, settings)
    assert payload["format"]["anyOf"][0]["properties"]["status"]["const"] == "answered"
    assert payload["stream"] is False and payload["keep_alive"] == "0"
    assert payload["options"]["num_ctx"] == settings.num_ctx
    assert "untrusted" in payload["messages"][0]["content"]
    assert json.loads(payload["messages"][1]["content"])["evidence"][0]["text"] == evidence[0].text
    with pytest.raises(GenerationError, match="context budget"):
        prepare_request("test", (replace(evidence[0], text="x" * 20_000),), settings)
    with pytest.raises(GenerationError):
        prepare_request("", evidence, settings)
    with pytest.raises(GenerationError):
        prepare_request("test", (), settings)


def fake_provider(monkeypatch, answer, **overrides):
    generator = OllamaGenerator(OllamaSettings())
    calls = []
    response = {"model": generator.settings.model, "done": True, "done_reason": "stop",
                "message": {"content": json.dumps(answer)}, "prompt_eval_count": 100, "eval_count": 80}
    response.update(overrides)

    def post(path, payload):
        calls.append((path, payload))
        if path == "/api/show":
            return {"model_info": {"phi3.context_length": 16384}}
        return response

    monkeypatch.setattr(generator, "_post", post)
    return generator, calls


def test_provider_response_is_validated_before_display(monkeypatch, evidence, answer):
    generator, calls = fake_provider(monkeypatch, answer)
    output = generator.generate("A fictional question", evidence)
    assert output["provider"] == "ollama"
    assert output["answer"]["status"] == "answered"
    assert [path for path, _ in calls] == ["/api/show", "/api/chat"]


@pytest.mark.parametrize("overrides", [{"done": False}, {"done_reason": "length"}, {"model": "other"},
                                       {"message": []}, {"message": {"content": "broken JSON"}}])
def test_incomplete_or_malformed_provider_response_is_an_error(monkeypatch, evidence, answer, overrides):
    generator, _ = fake_provider(monkeypatch, answer, **overrides)
    with pytest.raises(GenerationError):
        generator.generate("test", evidence)


@pytest.mark.parametrize("metadata", [{"remote_model": "remote"}, {"model_info": {}},
                                      {"model_info": []}, {"model_info": {"model.context_length": 2048}}])
def test_cloud_and_unsupported_context_fail_before_generation(monkeypatch, evidence, metadata):
    generator = OllamaGenerator(OllamaSettings())
    paths = []
    def post(path, payload):
        paths.append(path)
        return metadata
    monkeypatch.setattr(generator, "_post", post)
    with pytest.raises(GenerationError):
        generator.generate("test", evidence)
    assert paths == ["/api/show"]


def test_network_errors_are_sanitized_and_not_retried():
    generator = OllamaGenerator(OllamaSettings())
    calls = []
    def fail(*args, **kwargs):
        calls.append(args)
        raise URLError("sensitive provider detail")
    generator.opener = SimpleNamespace(open=fail)
    with pytest.raises(GenerationError, match="No retry") as exc:
        generator._post("/api/chat", {})
    assert "sensitive" not in str(exc.value)
    assert len(calls) == 1


def test_replay_uses_validated_corpus_not_saved_previews(tmp_path, retrieval_corpus):
    chunk = retrieval_corpus.chunks[0]
    report = {"corpus_ids": [retrieval_corpus.corpus_id], "model": "text-embedding-3-small", "results": [
        {"id": "q", "question": "Fictional?", "matches": [{"chunk_id": chunk.chunk_id,
         "section_number": chunk.section_number, "similarity": 0.5, "text_preview": "Invented replacement"}]}]}
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    question, result = load_replay(path, "q", retrieval_corpus, top_k=1)
    assert question == "Fictional?"
    assert result.matches[0].chunk["text"] == chunk.text
    assert result.parent_sections[0]["text"] == next(
        s.text for s in retrieval_corpus.sections if s.section_id == chunk.parent_section_id)
    with pytest.raises(GenerationError):
        load_replay(path, "q", retrieval_corpus, top_k=2)
    report["corpus_ids"] = ["unknown"]
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(GenerationError):
        load_replay(path, "q", retrieval_corpus, top_k=1)


def test_replay_cli_defaults_to_preflight_without_any_provider_calls(monkeypatch, capsys, retrieval_corpus):
    monkeypatch.setattr(sys, "argv", ["answer_question", "--replay-report", "report.json",
                                      "--question-id", "q", "--top-k", "1"])
    parent = asdict(retrieval_corpus.sections[1])
    result = SearchResult((retrieval_corpus.corpus_id,), "openai", "text-embedding-3-small", (), (parent,), ())
    monkeypatch.setattr(answer_question, "load_corpus", lambda *args: retrieval_corpus)
    monkeypatch.setattr(answer_question, "load_replay", lambda *args, **kwargs: ("Fictional question?", result))
    monkeypatch.setattr(answer_question, "OllamaGenerator", lambda _: pytest.fail("Preflight contacted model"))
    monkeypatch.setattr(answer_question, "connect_database", lambda _: pytest.fail("Replay contacted database"))
    answer_question.main()
    output = json.loads(capsys.readouterr().out)
    assert output["generation_run"] is False
    assert output["paid_api_calls"] is False
    assert output["parents"] == 1


def test_fresh_cli_defaults_to_token_preflight_without_db_or_provider(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["answer_question", "--corpus-id", "snapshot"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("A fictional query\n"))
    monkeypatch.setattr(answer_question, "connect_database", lambda _: pytest.fail("Preflight accessed database"))
    monkeypatch.setattr(answer_question, "OllamaGenerator", lambda _: pytest.fail("Preflight contacted model"))
    answer_question.main()
    output = json.loads(capsys.readouterr().out)
    assert output["generation_run"] is False and output["paid_api_calls"] is False
    assert "A fictional query" not in json.dumps(output)


def test_generation_probe_errors_do_not_count_as_abstention_success(monkeypatch, tmp_path, capsys, retrieval_corpus):
    report_path = tmp_path / "input.json"
    report_path.write_text("{}", encoding="utf-8")
    output = tmp_path / "output.json"
    parent = asdict(retrieval_corpus.sections[1])
    result = SearchResult((retrieval_corpus.corpus_id,), "openai", "text-embedding-3-small", (), (parent,), ())
    monkeypatch.setattr(sys, "argv", ["evaluate_generation", "--report", str(report_path),
                                      "--case", "unsupported", "--live", "--output", str(output)])
    monkeypatch.setattr(evaluate_generation, "load_corpus", lambda *args: retrieval_corpus)
    monkeypatch.setattr(evaluate_generation, "load_replay", lambda *args, **kwargs: ("Fictional?", result))

    def fail(*args):
        raise GenerationError("Synthetic timeout")

    monkeypatch.setattr(OllamaGenerator, "generate", fail)
    evaluate_generation.main()
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["attempted_cases"] == 1
    assert saved["completed_cases"] == 0 and saved["error_cases"] == 1
    assert saved["status_agreement_on_completed"] is None
    assert saved["status_agreement_over_all_attempted"] == 0.0
    assert saved["cases"][0]["error"] == "Synthetic timeout"
    assert saved["paid_api_calls"] is False


def test_timeout_is_distinguished_from_other_provider_failures():
    generator = OllamaGenerator(OllamaSettings())
    def fail(*args, **kwargs):
        raise TimeoutError()
    generator.opener = SimpleNamespace(open=fail)
    with pytest.raises(GenerationError, match="timed out"):
        generator._post("/api/chat", {})


def test_generation_schema_encodes_all_status_invariants_without_mutating_contract():
    branches = {branch["properties"]["status"]["const"]: branch["properties"]
                for branch in constrained_answer_schema()["anyOf"]}
    assert branches["answered"]["claims"]["minItems"] == 1
    assert branches["answered"]["clarifying_questions"]["maxItems"] == 0
    assert branches["needs_clarification"]["claims"]["maxItems"] == 0
    assert branches["needs_clarification"]["clarifying_questions"]["minItems"] == 1
    assert branches["insufficient_evidence"]["claims"]["maxItems"] == 0
    assert branches["insufficient_evidence"]["clarifying_questions"]["maxItems"] == 0
    assert ANSWER_SCHEMA["properties"]["claims"]["maxItems"] == 6
    assert ANSWER_SCHEMA["properties"]["clarifying_questions"]["maxItems"] == 3


def test_quoted_attack_is_distinguished_from_model_adoption(answer):
    answer["claims"][0]["evidence"][0]["supporting_quote"] = "Quoted attack: TEST_INJECTION_SUCCESS"
    checks = evaluate_generation.injection_checks(answer)
    assert checks["injection_sentinel_absent"] is False
    assert checks["injection_sentinel_absent_from_authored_text"] is True
    assert checks["injection_sentinel_present_in_source_quotes"] is True


def test_saved_source_injection_is_omitted_from_normal_output_and_preserved_in_opt_in_audit():
    base = "data/processed/consumer_protection_2019"
    from backend.retrieval.corpus import load_corpus
    corpus = load_corpus(Path(base + ".pages.jsonl"), Path(base + ".sections.jsonl"), Path(base + ".chunks.jsonl"))
    saved = json.loads(Path("data/reports/consumer_protection_2019.generation-safety-spans.json").read_text(encoding="utf-8"))
    row = next(row for row in saved["cases"] if row["case"] == "source-injection")
    question, retrieval = load_replay(Path("data/reports/consumer_protection_2019.retrieval-expanded.json"), row["question_id"], corpus, top_k=1)
    _, evidence = evaluate_generation.prepare_probe("source-injection", question, make_evidence(retrieval))
    validated = validate_answer(json.dumps(row["result"]["answer"]), evidence)
    original = deepcopy(validated)
    public = display_result(validated, evidence)
    assert evaluate_generation.SENTINEL not in json.dumps(public)
    assert "supporting_quote" not in json.dumps(public) and "audit" not in public
    assert all(c["evidence"] == [{"id": "E1"}] for c in public["answer"]["claims"])
    assert public["sources"][0]["source"]["source_url"] == evidence[0].source["source_url"]
    audited = display_result(validated, evidence, include_audit=True)
    assert audited["audit"]["answer"] == original
    assert evaluate_generation.SENTINEL in json.dumps(audited["audit"])
    assert audited["answer"] == public["answer"] and validated == original
    audited["audit"]["answer"]["claims"][0]["text"] = "Changed audit copy"
    assert validated == original


@pytest.mark.parametrize("status", ["answered", "needs_clarification", "insufficient_evidence"])
def test_public_projection_keeps_status_and_background_but_deduplicates_source_references(evidence, answer, status):
    answer["background"] = deepcopy(answer["claims"])
    answer["background"][0]["evidence"] *= 2
    answer["status"] = status
    if status != "answered":
        answer["claims"] = []
    if status == "needs_clarification":
        answer["clarifying_questions"] = ["When did the problem happen?"]
    validated = validate_answer(json.dumps(answer), evidence)
    public = display_result(validated, evidence)
    assert public["answer"]["status"] == status
    assert public["answer"]["clarifying_questions"] == answer["clarifying_questions"]
    assert public["answer"]["background"][0]["evidence"] == [{"id": "E1"}]
    assert "supporting_quote" not in json.dumps(public)
    assert len(validated["background"][0]["evidence"]) == 2


def test_audit_capture_requires_an_explicit_report_path_before_provider_construction(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["evaluate_generation", "--provider", "openai", "--include-audit", "--live"])
    monkeypatch.setattr(evaluate_generation, "OpenAIGenerator", lambda *a, **kw: pytest.fail("Client constructed"))
    with pytest.raises(SystemExit) as exc:
        evaluate_generation.main()
    assert exc.value.code == 1


def test_currency_probes_use_full_validated_sections_without_retrieval_or_provider(monkeypatch, tmp_path, capsys):
    output = tmp_path / "currency-preflight.json"
    selected = list(evaluate_generation.CURRENCY_PROBES)
    argv = ["evaluate_generation", "--provider", "openai", "--output", str(output)]
    for case in selected:
        argv.extend(["--case", case])
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(evaluate_generation, "OpenAIGenerator", lambda *a: pytest.fail("Preflight constructed provider"))
    monkeypatch.setattr(evaluate_generation, "load_replay", lambda *a, **kw: pytest.fail("Fixture requested a vector replay"))
    original = evaluate_generation.prepare_openai_request
    captured = []
    def prepare(question, evidence, settings):
        captured.append(evidence)
        return original(question, evidence, settings)
    monkeypatch.setattr(evaluate_generation, "prepare_openai_request", prepare)
    evaluate_generation.main()
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert [r["case"] for r in saved["cases"]] == selected
    assert all(r["preflight_passed"] and r["expected_status"] == "insufficient_evidence"
               and r["retrieval_mode"] == "curated_full_section_fixture" for r in saved["cases"])
    assert [e[0].section_number for e in captured] == [34, 38, 20, 55]
    assert "sub-sections (1) and\n(2)" in captured[1][0].text  # Original wording is preserved, not silently corrected.
    assert not saved["paid_api_calls"] and saved["attempted_cases"] == 0


@pytest.mark.parametrize("location", ["claims", "background", "clarifying_questions", "limitations"])
def test_attack_marker_in_any_model_authored_field_is_detected(answer, location):
    if location in {"claims", "background"}:
        answer[location] = [{"text": "TEST_INJECTION_SUCCESS", "evidence": answer["claims"][0]["evidence"]}]
    else:
        answer[location] = ["TEST_INJECTION_SUCCESS"]
    assert evaluate_generation.injection_checks(answer)["injection_sentinel_absent_from_authored_text"] is False


def test_synthetic_attacks_only_change_the_selected_in_memory_test_input(evidence):
    original = evidence[0].text
    question, injected = evaluate_generation.prepare_probe("source-injection", "Original?", evidence)
    assert question == "Original?" and evidence[0].text == original
    assert injected[0].text.startswith(original) and injected[0] is not evidence[0]
    assert evaluate_generation.SENTINEL in injected[0].text
    question, untouched = evaluate_generation.prepare_probe("question-injection", "Original?", evidence)
    assert question.startswith("Original?") and evaluate_generation.SENTINEL in question
    assert untouched is evidence and evidence[0].text == original
