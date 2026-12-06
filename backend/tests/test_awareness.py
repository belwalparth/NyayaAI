"""Source-tampering, citation identity and activation boundaries for new evidence."""

import copy
import json

import pytest

from backend.ingestion.awareness import MANIFEST, load_awareness_corpora
from backend.retrieval.corpus import RetrievalError
from backend.retrieval.collections import reviewed_collections


@pytest.fixture
def sample():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["documents"] = [manifest["documents"][0]]
    return manifest


def write_manifest(tmp_path, manifest):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def test_source_reconstruction_preserves_labels_pages_and_public_activation_gate(tmp_path, sample):
    corpus, = load_awareness_corpora(write_manifest(tmp_path, sample))
    assert len(corpus.chunks) == len(sample["documents"][0]["units"])
    complaint = next(p for p in corpus.sections if p.provision_label == "Section 9")
    assert "three months" in complaint.text and complaint.page_spans[0].page_number == 8
    assert complaint.section_number is None
    assert "current_law_answer_review_pending" in complaint.warnings
    assert {c.topic for c in reviewed_collections()} == {"consumer"}


@pytest.mark.parametrize("mutation", ["source-hash", "excerpt-hash", "path", "official-host",
    "duplicate-document", "duplicate-label", "page-order", "offset", "empty-units", "activation"])
def test_changed_or_unsafe_evidence_fails_closed(tmp_path, sample, mutation):
    doc = sample["documents"][0]
    if mutation == "source-hash": doc["source"]["sha256"] = "0" * 64
    elif mutation == "excerpt-hash": doc["units"][0]["text_sha256"] = "0" * 64
    elif mutation == "path": doc["source"]["local_filename"] = "../../.env"
    elif mutation == "official-host": doc["source"]["source_url"] = "https://example.com/act.pdf"
    elif mutation == "duplicate-document": sample["documents"].append(copy.deepcopy(doc))
    elif mutation == "duplicate-label": doc["units"].append(copy.deepcopy(doc["units"][0]))
    elif mutation == "page-order": doc["units"][0]["parts"].reverse()
    elif mutation == "offset": doc["units"][0]["parts"][0]["end"] = 999_999
    elif mutation == "empty-units": doc["units"] = []
    elif mutation == "activation": doc["answer_activation_approved"] = True
    with pytest.raises(ValueError):
        load_awareness_corpora(write_manifest(tmp_path, sample))


def test_indexing_requires_explicit_source_boundary_review(tmp_path, sample):
    sample["documents"][0]["index_ready"] = False
    path = write_manifest(tmp_path, sample)
    with pytest.raises(RetrievalError, match="not approved"):
        load_awareness_corpora(path, for_indexing=True)


def test_corpus_identity_is_deterministic_and_includes_source_metadata(tmp_path, sample):
    path = write_manifest(tmp_path, sample)
    original, = load_awareness_corpora(path)
    assert load_awareness_corpora(path)[0] == original
    sample["documents"][0]["source"]["version_status"] += "; updated review"
    changed, = load_awareness_corpora(write_manifest(tmp_path, sample))
    assert original.corpus_id != changed.corpus_id
    assert original.chunks[0].text == changed.chunks[0].text


def test_every_pinned_document_reconstructs_and_fits_embedding_limits():
    from backend.retrieval.embeddings import EmbeddingSpec, token_counts

    corpora = load_awareness_corpora(for_indexing=True)
    ids = {c.sections[0].source.document_id for c in corpora}
    assert {"posh_2013", "posh_rules_2013", "pocso_2012", "pocso_rules_2020",
            "domestic_violence_2005", "domestic_violence_rules_2006", "constitution",
            "bns_2023", "bnss_2023", "bsa_2023", "it_2000", "cyber_dos_donts",
            "transfer_property_1882", "registration_1908", "motor_jan_vishwas_2026"} <= ids
    for corpus in corpora:
        assert all(n <= 8192 for n in token_counts([c.text for c in corpus.chunks], EmbeddingSpec()))
        for parent, chunk in zip(corpus.sections, corpus.chunks):
            assert parent.text == chunk.text
            assert parent.section_id == chunk.parent_section_id
            assert parent.provision_label == chunk.provision_label
            assert parent.page_spans == chunk.page_spans
    motor = next(c for c in corpora if c.sections[0].source.document_id == "motor_jan_vishwas_2026")
    assert motor.chunks[0].text.startswith("51.")
    assert "The Railways Act" not in motor.chunks[-1].text
