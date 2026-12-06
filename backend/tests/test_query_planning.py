"""Planner traceability and grouped citation safeguards; no provider requests."""

from dataclasses import asdict, replace
import json

import pytest

from backend.generation.answers import GenerationError, LIMITATION_NOTICES
from backend.generation.spans import make_source_spans
from backend.query_planning import QueryPlan, grouped_input, request_plan, resolve_grouped, scope_need, validate_plan
from backend.retrieval.collections import _local_collections
from backend.retrieval.search import SearchResult


QUESTION = "An adult wants help and privacy."


def plan_object():
    return {"supplied_facts": ["An adult"], "constraints": ["privacy"], "missing_facts": [],
            "needs": [{"question": "What help is available?", "priority": 1, "search_query": "Help for an adult", "source_quotes": ["wants help"]},
                      {"question": "What privacy is available?", "priority": 2, "search_query": "Privacy for an adult seeking help", "source_quotes": ["privacy"]}]}


def test_plan_exact_anchors_and_distinct_ordered_needs():
    plan = validate_plan(json.dumps(plan_object()), QUESTION)
    assert len(plan.needs) == 2 and plan.constraints == ["privacy"]


@pytest.mark.parametrize("mutation", ["invented_fact", "invented_constraint", "invented_anchor", "duplicate_priority", "boolean_priority", "duplicate_query", "too_many", "extra_field"])
def test_bad_plans_are_rejected(mutation):
    data = plan_object()
    if mutation == "invented_fact": data["supplied_facts"] = ["A child"]
    elif mutation == "invented_constraint": data["constraints"] = ["Consent to complain"]
    elif mutation == "invented_anchor": data["needs"][0]["source_quotes"] = ["A woman"]
    elif mutation == "duplicate_priority": data["needs"][1]["priority"] = 1
    elif mutation == "boolean_priority": data["needs"][0]["priority"] = True
    elif mutation == "duplicate_query": data["needs"][1]["search_query"] = data["needs"][0]["search_query"]
    elif mutation == "too_many": data["needs"] *= 2
    elif mutation == "extra_field": data["confidence"] = 1
    with pytest.raises(ValueError):
        validate_plan(json.dumps(data), QUESTION)


def test_duplicate_json_fields_are_rejected():
    content = json.dumps(plan_object()).replace('"constraints": ["privacy"]', '"constraints": [], "constraints": ["privacy"]')
    with pytest.raises(ValueError, match="Duplicate"):
        validate_plan(content, QUESTION)


def test_explicit_synthetic_audit_receives_draft_before_failed_validation():
    from types import SimpleNamespace
    data = plan_object()
    data["needs"][0]["priority"] = 3
    content = json.dumps(data)
    def create(**kwargs):
        assert kwargs["store"] is False
        return SimpleNamespace(status="completed", output_text=content, usage=None)
    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    observed = []
    with pytest.raises(ValueError):
        request_plan(client, "test-model", QUESTION, on_output=lambda text, usage: observed.append((text, usage)))
    assert observed == [(content, {})]


def result(parent_id, number):
    parent = {"section_id": parent_id * 64, "text": f"Complete synthetic provision {number} including its conditions.",
              "section_number": number, "source": {"source_url": "https://example.gov.in/test.pdf"},
              "page_spans": [], "warnings": []}
    return SearchResult(("enabled",), "synthetic-test", "fixture", (), (parent,), ())


def selected_answer(evidence):
    return {"status": "answered", "claims": [{"text": "A conditional source statement.", "evidence": [{"span_id": make_source_spans(evidence)[0].id}]}],
            "background": [], "clarifying_questions": [], "limitations": [LIMITATION_NOTICES[0]], "supportive_opening": ""}


def test_grouped_answers_preserve_need_scope_and_mixed_outcomes():
    plan = QueryPlan.model_validate(plan_object())
    messages, schema, associations = grouped_input(QUESTION, plan, [result("a", 1), result("b", 2)])
    payload = json.loads(messages[1]["content"])
    assert payload["question"] == QUESTION
    assert payload["candidate_evidence_by_need"] == {"N1": ["E1"], "N2": ["E2"]}
    answer = selected_answer(associations["N1"])
    unsupported = {"status": "insufficient_evidence", "claims": [], "background": [], "clarifying_questions": [], "limitations": [LIMITATION_NOTICES[1]], "supportive_opening": ""}
    output = {"responses": [{"need_id": "N1", "answer": answer}, {"need_id": "N2", "answer": unsupported}]}
    resolved = resolve_grouped(json.dumps(output), associations)
    assert [r["answer"]["status"] for r in resolved] == ["answered", "insufficient_evidence"]
    assert resolved[0]["validation"]["claim_support_verified"] is False


@pytest.mark.parametrize("mutation", ["wrong_need_citation", "missing_need", "duplicate_need", "reorder", "extra_field", "uncited_assurance"])
def test_grouped_answers_cannot_bypass_existing_guards(mutation):
    plan = QueryPlan.model_validate(plan_object())
    _, _, associations = grouped_input(QUESTION, plan, [result("a", 1), result("b", 2)])
    items = [{"need_id": i, "answer": selected_answer(group)} for i, group in associations.items()]
    if mutation == "wrong_need_citation": items[0]["answer"] = selected_answer(associations["N2"])
    elif mutation == "missing_need": items.pop()
    elif mutation == "duplicate_need": items[1]["need_id"] = "N1"
    elif mutation == "reorder": items.reverse()
    elif mutation == "extra_field": items[0]["guarantee"] = "anonymous"
    elif mutation == "uncited_assurance": items[0]["answer"]["supportive_opening"] = "You can stay anonymous."
    with pytest.raises((ValueError, GenerationError)):
        resolve_grouped(json.dumps({"responses": items}), associations)


def test_scoped_evidence_retains_consumer_corrections_and_rejects_tampering():
    collections = _local_collections()
    corpora = {c.corpus_id: c for g in collections for c in g.corpora}
    consumer = collections[0]
    parent = next(p for p in consumer.corpora[0].sections if p.section_number == 38)
    chunk = next(c for c in consumer.corpora[0].chunks if c.parent_section_id == parent.section_id)
    from backend.retrieval.search import Match
    seed = SearchResult(tuple(corpora), "synthetic-test", "fixture", (Match(consumer.corpora[0].corpus_id, asdict(chunk), 0.5),), (asdict(parent),), ())
    selected = scope_need(seed, collections, 1)
    assert any(p.get("provision_label", "").startswith("Corrigendum") for p in selected.parent_sections)
    changed = replace(seed, parent_sections=({**asdict(parent), "text": "changed"},))
    with pytest.raises(ValueError):
        scope_need(seed, collections, 0)
    from backend.retrieval.corpus import RetrievalError
    with pytest.raises(RetrievalError):
        scope_need(changed, collections, 1)
