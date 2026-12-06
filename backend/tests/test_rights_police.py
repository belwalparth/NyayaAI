"""The incremental batch fills specific gaps without duplicating old evidence."""

import json
from pathlib import Path

import pytest

from backend.ingestion.awareness import load_awareness_corpora
from scripts.evaluate_rights_police import RIGHTS_MANIFEST, load_cases


@pytest.fixture(scope="module")
def sources():
    return load_awareness_corpora(), load_awareness_corpora(RIGHTS_MANIFEST, for_indexing=True)


def test_original_corpus_identity_is_preserved_and_new_provisions_are_distinct(sources):
    original, new = sources
    baseline = json.loads(Path("data/reports/awareness.verification.json").read_text(encoding="utf-8"))
    assert {c.corpus_id for c in original} == {d["corpus_id"] for d in baseline["documents"]}
    assert sum(len(c.chunks) for c in original) == 222
    old_labels = {(p.source.document_id, p.provision_label) for c in original for p in c.sections}
    new_labels = {(p.source.document_id, p.provision_label) for c in new for p in c.sections}
    assert not old_labels & new_labels
    assert len(new_labels) == sum(len(c.chunks) for c in new) == 39


def test_batch_retains_material_conditions_instead_of_only_headlines(sources):
    _, new = sources
    units = {(p.source.document_id, p.provision_label): " ".join(p.text.split())
             for c in new for p in c.sections}
    assert "shall not be excessive" in units["bnss_2023", "Section 484"]
    assert "No statement made by any person" in units["bnss_2023", "Section 181"]
    assert "be signed by the person making it" in units["bnss_2023", "Section 181"]
    assert "a woman or a child" in units["legal_services_1987", "Section 12"]
    assert "prima facie" in units["legal_services_1987", "Section 13"]
    assert "court" in units["bnss_2023", "Section 487"].lower()
    assert "detained for some matter other than" in units["bnss_2023", "Section 487"]


def test_all_public_probe_targets_exist_in_combined_corpus(sources):
    original, new = sources
    cases = load_cases((*original, *new))
    assert len(cases) == 13
    assert {c["id"] for c in cases} == {f"rp{i:02d}" for i in range(1, 14)}
