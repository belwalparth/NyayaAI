"""Collection scope and mixed-source checks, with synthetic vectors only."""

from dataclasses import asdict, replace

import pytest

from backend.answering import consumer_collection
from backend.api.contracts import QuestionRequest
from backend.ingestion.chunking import build_chunks, load_pages, write_jsonl
from backend.ingestion.extraction import write_pages
from backend.retrieval.collections import (LegalCollection, TopicUnavailable, expand_collection_context,
    reviewed_collections, select_collections, search_collections)
from backend.retrieval.corpus import RetrievalError, load_corpus
from backend.retrieval.database import import_corpus, save_embedding
from backend.retrieval.search import SearchResult
from backend.tests.test_retrieval_database import connection, TEST_SPEC, vector


@pytest.fixture
def other_corpus(corpus_files, tmp_path):
    pages, _ = load_pages(corpus_files[0])
    source = replace(pages[0].source, document_id="fictional_motor_test", title="Fictional second collection", sha256="c" * 64)
    pages = [replace(p, source=source) for p in pages]
    paths = [tmp_path / f"other.{name}.jsonl" for name in ("pages", "sections", "chunks")]
    write_pages(pages, paths[0])
    loaded, checksum = load_pages(paths[0])
    sections, chunks = build_chunks(loaded, checksum, expected_pages=1, expected_sections=2, soft_limit=130)
    write_jsonl(sections, paths[1]); write_jsonl(chunks, paths[2])
    return load_corpus(*paths, expected_pages=1, expected_sections=2)


def test_defaults_available_topics_and_unavailable_topic(retrieval_corpus):
    assert QuestionRequest(question="Test?").topic == "auto"
    available = reviewed_collections()
    assert len(available) == 1 and available[0].topic == "consumer"
    assert len(available[0].corpora) == 7
    assert select_collections("auto", available) == available
    assert select_collections("consumer", available) == available
    with pytest.raises(TopicUnavailable):
        select_collections("motor_traffic", available)
    with pytest.raises(RetrievalError):
        select_collections("auto", available + available)


def test_mixed_context_preserves_consumer_links_and_other_sources(other_corpus):
    original, updates = consumer_collection()
    selected = (LegalCollection("consumer", (original, *updates), True), LegalCollection("motor_traffic", (other_corpus,)))
    parent = next(p for p in original.sections if p.section_number == 38)
    other = next(p for p in other_corpus.sections if p.section_number == 1)
    ids = tuple(c.corpus_id for collection in selected for c in collection.corpora)
    result = SearchResult(ids, "synthetic-test", TEST_SPEC.model, (), (asdict(parent), asdict(other)), ())
    expanded = expand_collection_context(result, selected)
    assert asdict(other) in expanded.parent_sections and asdict(parent) in expanded.parent_sections
    assert any(p.get("provision_label", "").startswith("Corrigendum") for p in expanded.parent_sections)
    tampered = replace(result, parent_sections=({**asdict(other), "text": "unreviewed replacement"},))
    with pytest.raises(RetrievalError):
        expand_collection_context(tampered, selected)
    with pytest.raises(RetrievalError):
        expand_collection_context(replace(result, corpus_ids=("unapproved",)), selected)


@pytest.mark.integration
@pytest.mark.parametrize("topic", ["auto", "consumer", "motor_traffic"])
def test_one_embedding_searches_all_despite_section_preference(connection, retrieval_corpus, other_corpus, topic):
    available = (LegalCollection("consumer", (retrieval_corpus,)), LegalCollection("motor_traffic", (other_corpus,)))
    for collection, value in zip(available, (vector(0, 1), vector(1))):
        for corpus in collection.corpora:
            import_corpus(connection, corpus)
            for chunk in corpus.chunks:
                save_embedding(connection, chunk.chunk_id, chunk.text, TEST_SPEC, value, 1)
    calls = []
    class Embedder:
        def embed(self, texts, spec):
            calls.extend(texts)
            return [vector(1)]
    selected = select_collections(topic, available)
    result = search_collections("Fictional search", connection, available, TEST_SPEC, Embedder(), top_k=2,
                                preferred=selected if topic != "auto" else ())
    expected_id = other_corpus.corpus_id
    assert calls == ["Fictional search"]
    assert {match.corpus_id for match in result.matches} == {expected_id}
    assert set(result.corpus_ids) == {retrieval_corpus.corpus_id, other_corpus.corpus_id}


def test_preference_breaks_close_matches_without_changing_similarity(monkeypatch, retrieval_corpus, other_corpus):
    from backend.retrieval.search import Match
    available = (LegalCollection("consumer", (retrieval_corpus,)), LegalCollection("motor_traffic", (other_corpus,)))
    def fake_retrieve(question, connection, ids, spec, embedder, **kwargs):
        assert set(ids) == {retrieval_corpus.corpus_id, other_corpus.corpus_id}
        assert kwargs == {"top_k": 20}
        matches = tuple(Match(c.corpus_id, asdict(c.chunks[0]), score)
                        for c, score in ((retrieval_corpus, 0.5), (other_corpus, 0.505)))
        return SearchResult(tuple(ids), TEST_SPEC.provider, TEST_SPEC.model, matches,
                            tuple(asdict(next(p for p in c.sections if p.section_id == c.chunks[0].parent_section_id))
                                  for c in (retrieval_corpus, other_corpus)), ())
    monkeypatch.setattr("backend.retrieval.collections.retrieve_question", fake_retrieve)
    automatic = search_collections("Test", None, available, TEST_SPEC, None, top_k=1)
    preferred = search_collections("Test", None, available, TEST_SPEC, None, top_k=1, preferred=available[:1])
    assert automatic.matches[0].corpus_id == other_corpus.corpus_id
    assert preferred.matches[0].corpus_id == retrieval_corpus.corpus_id
    assert preferred.matches[0].similarity == 0.5
    assert len(preferred.parent_sections) == 1
    with pytest.raises(RetrievalError, match="enabled"):
        search_collections("Test", None, available[:1], TEST_SPEC, None, preferred=available[1:])
