"""Definition and application context must stay inside selected source snapshots."""

from dataclasses import asdict, replace

import pytest

from backend.ingestion.awareness import load_awareness_corpora
from backend.retrieval.collections import LegalCollection, expand_collection_context
from backend.retrieval.search import Match, SearchResult


@pytest.fixture(scope="module")
def documents():
    corpora = load_awareness_corpora()
    return {c.sections[0].source.document_id: c for c in corpora}


def seed(corpora, source, label):
    parent = next(p for p in source.sections if p.provision_label == label)
    chunk = next(c for c in source.chunks if c.parent_section_id == parent.section_id)
    return SearchResult(tuple(c.corpus_id for c in corpora), "synthetic-test", "fixture",
                        (Match(source.corpus_id, asdict(chunk), 0.5),), (asdict(parent),), ())


def test_domestic_remedy_hit_includes_definition_help_and_application_in_both_scopes(documents):
    domestic, criminal = documents["domestic_violence_2005"], documents["bns_2023"]
    women = LegalCollection("women_safety", (domestic, criminal))
    broader = (women, LegalCollection("cyber_digital", (criminal,)))
    result = seed((domestic, criminal), domestic, "Section 22")
    selected = expand_collection_context(result, (women,))
    automatic = expand_collection_context(result, broader)
    assert automatic.parent_sections == selected.parent_sections
    assert {p["provision_label"] for p in selected.parent_sections} == {"Section 22", "Section 3", "Section 5", "Section 12"}
    assert selected.matches == result.matches
    assert "linked_awareness_context_added" in selected.warnings
    assert "dowry" in next(p["text"] for p in selected.parent_sections if p["provision_label"] == "Section 3")


def test_cruelty_offence_retains_definition_without_adding_other_collections(documents):
    criminal = documents["bns_2023"]
    result = seed((criminal,), criminal, "Section 85")
    expanded = expand_collection_context(result, (LegalCollection("criminal", (criminal,)),))
    assert {p["provision_label"] for p in expanded.parent_sections} == {"Section 85", "Section 86"}
    assert all(p["source"]["document_id"] == "bns_2023" for p in expanded.parent_sections)


def test_missing_context_is_flagged_without_reaching_into_unselected_sources(documents):
    domestic = documents["domestic_violence_2005"]
    result = seed((domestic,), domestic, "Section 22")
    restricted = replace(domestic, sections=tuple(p for p in domestic.sections if p.provision_label == "Section 22"))
    expanded = expand_collection_context(result, (LegalCollection("women_safety", (restricted,)),))
    assert expanded.parent_sections == result.parent_sections
    assert "linked_awareness_context_missing" in expanded.warnings


@pytest.mark.parametrize("document,hit,required", [
    ("posh_2013", "Section 12", {"Section 2", "Section 9"}),
    ("pocso_2012", "Section 21", {"Section 2", "Section 19", "Section 24"}),
    ("transfer_property_1882", "Section 108", {"Section 105", "Section 106", "Section 117"}),
    ("registration_1908", "Section 49", {"Section 17"}),
    ("it_2000", "Section 66", {"Section 43"}),
    ("bsa_2023", "Section 61", {"Section 62", "Section 63"}),
])
def test_shared_context_across_life_areas(documents, document, hit, required):
    corpus = documents[document]
    result = seed((corpus,), corpus, hit)
    expanded = expand_collection_context(result, (LegalCollection("criminal", (corpus,)),))
    assert required <= {p["provision_label"] for p in expanded.parent_sections}
    assert expanded.matches == result.matches
    assert all(p in [asdict(s) for s in corpus.sections] for p in expanded.parent_sections)


def test_supporting_context_never_uses_different_pdf_version(documents):
    from backend.retrieval.supporting_context import add_supporting_context
    corpus = documents["bns_2023"]
    result = seed((corpus,), corpus, "Section 85")
    definition = asdict(next(p for p in corpus.sections if p.provision_label == "Section 86"))
    definition["source"]["sha256"] = "f" * 64
    expanded = add_supporting_context(result, (definition,))
    assert expanded.parent_sections == result.parent_sections
    assert "linked_awareness_context_missing" in expanded.warnings


def test_context_budget_keeps_complete_provisions_and_warns(documents, monkeypatch):
    from backend.retrieval.supporting_context import add_supporting_context
    corpus = documents["domestic_violence_2005"]
    result = seed((corpus,), corpus, "Section 22")
    monkeypatch.setattr("backend.retrieval.supporting_context.MAX_ADDED_PARENTS", 1)
    expanded = add_supporting_context(result, tuple(asdict(p) for p in corpus.sections))
    assert len(expanded.parent_sections) == 2
    assert "supporting_context_budget_reached" in expanded.warnings
    assert expanded.parent_sections[-1]["text"] == next(p.text for p in corpus.sections if p.provision_label == "Section 3")
