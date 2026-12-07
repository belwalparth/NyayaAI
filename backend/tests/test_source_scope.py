"""Known regional-scope snapshot stays archived but cannot enter new answers."""

from dataclasses import asdict, replace
import json

import pytest

from backend.generation.answers import Evidence, make_evidence
from backend.generation.openai_provider import OpenAISettings, prepare_openai_request
from backend.generation.ollama import build_messages
from backend.ingestion.awareness import load_awareness_corpora
from backend.retrieval.collections import LegalCollection
from backend.retrieval.corpus import RetrievalError
from backend.retrieval.search import SearchResult
from backend.retrieval.source_scope import EXCLUSIONS, exclusion_reason


@pytest.fixture(scope="module")
def archive():
    return next(c for c in load_awareness_corpora() if c.sections[0].source.document_id == "registration_1908")


def test_known_pdf_and_document_aliases_remain_excluded():
    entry = EXCLUSIONS[0]
    assert exclusion_reason(entry.document_id, "a" * 64)
    assert exclusion_reason("renamed_source", entry.sha256.upper())
    assert exclusion_reason("transfer_property_1882", "a" * 64) is None


def test_archive_retains_pinned_evidence_for_scope_review(archive):
    assert len(archive.sections) == len(archive.chunks) == 7
    parent = next(p for p in archive.sections if p.provision_label == "Section 17")
    assert parent.source.sha256 == EXCLUSIONS[0].sha256
    assert "Registration (Rajasthan Amendment)" in parent.text
    assert "Central source" in parent.source.jurisdiction


def test_collection_registration_fails_before_any_search_or_model_call(archive):
    with pytest.raises(RetrievalError, match="jurisdiction"):
        LegalCollection("rental", (archive,))
    renamed = replace(archive, sections=tuple(replace(p, source=replace(p.source, document_id="renamed")) for p in archive.sections))
    with pytest.raises(RetrievalError, match="jurisdiction"):
        LegalCollection("rental", (renamed,))


def test_raw_retrieval_cannot_bypass_generation_gate(archive):
    parent = next(p for p in archive.sections if p.provision_label == "Section 17")
    # PostgreSQL JSON representation, not only Python dataclass objects.
    record = json.loads(json.dumps(asdict(parent)))
    raw = SearchResult((archive.corpus_id,), "synthetic-test", "fixture", (), (record,), ())
    with pytest.raises(RetrievalError, match="jurisdiction"):
        make_evidence(raw)


@pytest.mark.parametrize("path", ["span_openai", "local_ollama"])
def test_manually_constructed_evidence_is_rejected_before_provider_call(archive, path):
    parent = archive.sections[0]
    evidence = (Evidence("E1", parent.section_id, parent.text, asdict(parent.source), None,
                         [], [], parent.provision_label),)
    with pytest.raises(RetrievalError, match="jurisdiction"):
        if path == "span_openai":
            prepare_openai_request("Synthetic registration question", evidence, OpenAISettings())
        else:
            build_messages("Synthetic registration question", evidence)
