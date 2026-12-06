"""Exact extraction and citation scope; no model or API requests."""

from dataclasses import replace
import json

import pytest

from backend.generation.answers import Evidence, GenerationError, LIMITATION_NOTICES
from backend.generation.spans import make_source_spans, prepare_span_input, resolve_span_answer


@pytest.fixture
def evidence():
    return (Evidence("E1", "a" * 64,
        "The Commission shall refer the\nGAZETTE PAGE HEADER\nmatter for mediation when consent is given.\n",
        {"source_url": "https://example.gov.in/test.pdf"}, 37, [], []),)


def selection(span_id, status="answered"):
    return {"status": status,
            "claims": [{"text": "A test referral rule with a condition.", "evidence": [{"span_id": span_id}]}] if status == "answered" else [],
            "background": [{"text": "General source context.", "evidence": [{"span_id": span_id}]}] if status != "answered" else [],
            "clarifying_questions": ["What date applies?"] if status == "needs_clarification" else [],
            "limitations": [LIMITATION_NOTICES[0]]}


def test_spans_cover_every_character_and_offsets_are_stable(evidence):
    text = ("A qualification; preserve Unicode \u2014 and whitespace.\n" * 52) + "tail"
    item = replace(evidence[0], text=text)
    spans = make_source_spans((item,))
    assert "".join(s.text for s in spans) == text
    assert spans[0].start_char == 0 and spans[-1].end_char == len(text)
    assert all(a.end_char == b.start_char for a, b in zip(spans, spans[1:]))
    assert all(s.text == text[s.start_char:s.end_char] and 12 <= len(s.text.strip()) <= 1600 for s in spans)
    other = replace(item, id="E2", section_id="b" * 64)
    assert {s.id for s in make_source_spans((other, item)) if s.section_id == item.section_id} == {s.id for s in spans}
    messages, _ = prepare_span_input("Test?", (item,))
    supplied = json.loads(messages[1]["content"])["evidence"][0]
    assert "".join(p["text"] for p in supplied["passages"]) == text


@pytest.mark.parametrize("status", ["answered", "needs_clarification", "insufficient_evidence"])
def test_quotes_are_extracted_exactly_including_headers_for_all_statuses(evidence, status):
    span = make_source_spans(evidence)[0]
    answer, locations = resolve_span_answer(json.dumps(selection(span.id, status)), evidence)
    field = "claims" if status == "answered" else "background"
    assert answer[field][0]["evidence"] == [{"id": "E1", "supporting_quote": evidence[0].text}]
    assert "GAZETTE PAGE HEADER" in answer[field][0]["evidence"][0]["supporting_quote"]
    assert locations == [{"span_id": span.id, "evidence_id": "E1", "section_id": evidence[0].section_id,
                          "start_char": 0, "end_char": len(evidence[0].text)}]


@pytest.mark.parametrize("mutation", ["unknown", "wrong-snapshot", "model-quote", "model-url", "no-citation", "bad-status", "duplicate-key"])
def test_selection_cannot_invent_or_override_source_quotes(evidence, mutation):
    answer = selection(make_source_spans(evidence)[0].id)
    ref = answer["claims"][0]["evidence"][0]
    if mutation == "unknown":
        ref["span_id"] = "invented:0"
    elif mutation == "wrong-snapshot":
        ref["span_id"] = make_source_spans((replace(evidence[0], section_id="b" * 64),))[0].id
    elif mutation == "model-quote":
        ref["supporting_quote"] = "A model-written edited quote."
    elif mutation == "model-url":
        ref["source_url"] = "https://invented.invalid"
    elif mutation == "no-citation":
        answer["claims"][0]["evidence"] = []
    elif mutation == "bad-status":
        answer["status"] = "insufficient_evidence"
    content = json.dumps(answer)
    if mutation == "duplicate-key":
        content = content.replace('"span_id":', '"span_id": "invented", "span_id":')
    with pytest.raises(GenerationError):
        resolve_span_answer(content, evidence)


def test_ambiguous_prefix_ids_fail_closed(evidence):
    conflicting = replace(evidence[0], id="E2", section_id="a" * 12 + "b" * 52)
    with pytest.raises(GenerationError, match="Ambiguous"):
        make_source_spans((evidence[0], conflicting))


def test_real_span_does_not_prove_claim_support(evidence):
    answer = selection(make_source_spans(evidence)[0].id)
    answer["claims"][0]["text"] = "A misleading claim despite a valid passage ID."
    resolved, _ = resolve_span_answer(json.dumps(answer), evidence)
    assert resolved["claims"][0]["text"] == answer["claims"][0]["text"]


def test_supportive_opening_is_separate_from_the_cited_legal_claim(evidence):
    answer = selection(make_source_spans(evidence)[0].id)
    answer["supportive_opening"] = "I'm sorry you're dealing with this."
    resolved, _ = resolve_span_answer(json.dumps(answer), evidence)
    assert resolved["supportive_opening"] == answer["supportive_opening"]
    assert resolved["claims"][0]["evidence"][0]["supporting_quote"] == evidence[0].text
    _, schema = prepare_span_input("Test?", evidence)
    assert "supportive_opening" in schema["required"]


@pytest.mark.parametrize("opening", ["You will definitely win.", "You must file a complaint today.", None, {}])
def test_supportive_opening_cannot_bypass_citation_checks(evidence, opening):
    answer = selection(make_source_spans(evidence)[0].id)
    answer["supportive_opening"] = opening
    with pytest.raises(GenerationError):
        resolve_span_answer(json.dumps(answer), evidence)
