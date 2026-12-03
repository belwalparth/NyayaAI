"""Supporting sources retain provenance and cannot silently replace the Act."""

from dataclasses import asdict, replace
import json
from pathlib import Path

import pytest

from backend.generation.answers import display_result, make_evidence
from backend.ingestion.consumer_updates import MANIFEST, load_consumer_updates
from backend.retrieval.consumer_updates import expand_consumer_context
from backend.ingestion.extraction import ExtractionError
from backend.retrieval.corpus import RetrievalError, load_corpus
from backend.retrieval.search import Match, SearchResult


@pytest.fixture(scope="module")
def collection():
    base = "data/processed/consumer_protection_2019"
    original = load_corpus(Path(base + ".pages.jsonl"), Path(base + ".sections.jsonl"), Path(base + ".chunks.jsonl"))
    return original, load_consumer_updates()


def test_reviewed_instruments_are_explicitly_labelled_and_no_future_rules_are_imported(collection):
    _, updates = collection
    assert len(updates) == 6 and sum(len(c.chunks) for c in updates) == 7
    assert all(p.section_number is None and p.provision_label for c in updates for p in c.sections)
    assert all("ecommerce" not in c.sections[0].source.document_id for c in updates)
    correction = updates[0].sections[0]
    assert "reviewed_manual_excerpt_transcription" in correction.warnings
    assert "sub-sections (2)\nand (3)" in correction.text


@pytest.mark.parametrize("mutation", ["pdf-checksum", "excerpt-checksum", "path-traversal"])
def test_source_or_reviewed_excerpt_changes_fail_closed(tmp_path, mutation):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if mutation == "pdf-checksum":
        manifest["documents"][0]["source"]["sha256"] = "0" * 64
    elif mutation == "excerpt-checksum":
        manifest["documents"][0]["units"][0]["text_sha256"] = "0" * 64
    else:
        manifest["documents"][0]["source"]["local_filename"] = "../../.env"
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises((RetrievalError, ExtractionError)):
        load_consumer_updates(path)


def test_linked_correction_stays_separate_and_respects_selected_snapshots(collection):
    original, updates = collection
    parent = next(p for p in original.sections if p.section_number == 38)
    chunk = next(c for c in original.chunks if c.section_number == 38)
    vector = SearchResult((original.corpus_id, *(c.corpus_id for c in updates)), "synthetic-test", "test",
                          (Match(original.corpus_id, asdict(chunk), 0.8),), (asdict(parent),), ())
    expanded = expand_consumer_context(vector, original, updates)
    assert expanded.matches == vector.matches and expanded.parent_sections[0] == asdict(parent)
    assert "sub-sections (1) and\n(2)" in parent.text
    assert any(p.get("provision_label", "").startswith("Corrigendum") for p in expanded.parent_sections)
    assert "linked_consumer_sources_added" in expanded.warnings
    limited = replace(vector, corpus_ids=(original.corpus_id,))
    assert expand_consumer_context(limited, original, updates).parent_sections == limited.parent_sections
    bad = replace(vector, parent_sections=({**asdict(parent), "text": "changed"},))
    with pytest.raises(RetrievalError, match="differs"):
        expand_consumer_context(bad, original, updates)


def test_supporting_rule_is_not_misrepresented_as_an_act_section(collection):
    _, updates = collection
    rule = next(c for c in updates if "jurisdiction" in c.sections[0].source.document_id)
    result = SearchResult((rule.corpus_id,), "fixture", "fixture", (), tuple(asdict(p) for p in rule.sections), ())
    evidence = make_evidence(result)
    assert len(evidence) == 1 and evidence[0].section_number is None
    assert "Rules 1-5" in evidence[0].provision_label
    answer = {"status": "answered", "claims": [{"text": "Test.", "evidence": [
        {"id": "E1", "supporting_quote": evidence[0].text[:100]}]}],
        "background": [], "clarifying_questions": [], "limitations": []}
    rendered = display_result(answer, evidence)
    assert rendered["sources"][0]["provision_label"] == evidence[0].provision_label
    assert rendered["sources"][0]["section_number"] is None
