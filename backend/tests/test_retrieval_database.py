"""Real PostgreSQL tests using known synthetic vectors, never semantic quality claims."""

from dataclasses import replace
import os
import uuid

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
import pytest

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.database import (
    connect_database, import_corpus, initialize_database, missing_embeddings, save_embedding,
)
from backend.retrieval.embeddings import EmbeddingSpec
from backend.retrieval.indexing import index_missing
from backend.retrieval.search import search_exact
from backend.retrieval.hybrid import lookup_sections, search_hybrid, search_keywords


pytestmark = pytest.mark.integration
TEST_SPEC = EmbeddingSpec(provider="synthetic-test")


@pytest.fixture
def connection():
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL explicitly for disposable-schema integration tests")
    if conninfo_to_dict(url).get("host") not in {"db", "localhost", "127.0.0.1"}:
        pytest.fail("Integration tests require an explicit local database host")
    schema = "test_" + uuid.uuid4().hex
    with connect_database(url, schema=schema) as conn:
        initialize_database(conn, schema=schema)
        try:
            yield conn
        finally:
            # Only this fixture's generated schema is removed; development evidence
            # in the nyaya schema and the persistent database volume are untouched.
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def vector(a, b=0.0):
    return [a, b] + [0.0] * 1534


def test_supporting_instruments_import_search_and_keep_provision_labels(connection):
    from backend.ingestion.consumer_updates import load_consumer_updates
    from backend.generation.answers import make_evidence
    updates = load_consumer_updates()
    for corpus in updates:
        import_corpus(connection, corpus)
        import_corpus(connection, corpus)
        for chunk in corpus.chunks:
            save_embedding(connection, chunk.chunk_id, chunk.text, TEST_SPEC, vector(1), 1)
    result = search_exact(connection, [c.corpus_id for c in updates], TEST_SPEC, vector(1), top_k=7)
    assert len(result.matches) == 7 and len(result.parent_sections) == 7
    evidence = make_evidence(result)
    assert all(e.section_number is None and e.provision_label for e in evidence)
    assert {e.text for e in evidence} == {p.text for c in updates for p in c.sections}


def embed_fixture(connection, corpus):
    import_corpus(connection, corpus)
    for chunk in corpus.chunks:
        value = vector(0, 1) if chunk.section_number == 1 else vector(1, 0.1 * (chunk.chunk_index - 1))
        save_embedding(connection, chunk.chunk_id, chunk.text, TEST_SPEC, value, 1)


def test_schema_foreign_keys_idempotence_and_model_scoped_cache(connection, retrieval_corpus):
    corpus = retrieval_corpus
    initialize_database(connection, schema=connection.execute("SELECT current_schema()").fetchone()[0])
    import_corpus(connection, corpus)
    import_corpus(connection, corpus)
    assert connection.execute("SELECT count(*) FROM chunks").fetchone()[0] == 3
    chunk = corpus.chunks[0]
    save_embedding(connection, chunk.chunk_id, chunk.text, TEST_SPEC, vector(1), 1)
    assert len(missing_embeddings(connection, corpus.corpus_id, TEST_SPEC)) == 2
    assert len(missing_embeddings(connection, corpus.corpus_id, EmbeddingSpec())) == 3
    assert len(missing_embeddings(connection, corpus.corpus_id,
                                  replace(TEST_SPEC, model="text-embedding-3-large"))) == 3
    with pytest.raises(RetrievalError, match="does not match"):
        save_embedding(connection, chunk.chunk_id, chunk.text + "modified", TEST_SPEC, vector(1), 1)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        connection.execute("""INSERT INTO embeddings
            SELECT chunk_id, 'invalid-fingerprint', provider, 'another-model', dimensions,
                   input_tokens, embedding FROM embeddings LIMIT 1""")


def test_exact_cosine_ranking_and_deduplicated_complete_parent(connection, retrieval_corpus):
    embed_fixture(connection, retrieval_corpus)
    result = search_exact(connection, [retrieval_corpus.corpus_id], TEST_SPEC, vector(1), top_k=2)
    assert [match.chunk["section_number"] for match in result.matches] == [2, 2]
    assert result.matches[0].similarity == pytest.approx(1)
    assert result.matches[0].similarity > result.matches[1].similarity > 0.9
    assert len(result.parent_sections) == 1
    assert result.parent_sections[0]["text"] == next(s.text for s in retrieval_corpus.sections if s.section_number == 2)
    assert "synthetic_vectors_not_semantic_retrieval" in result.warnings
    assert all(match.chunk["source"]["version_status"] == "Unverified" for match in result.matches)


def test_missing_embeddings_unknown_corpus_wrong_model_and_invalid_k_fail(connection, retrieval_corpus):
    import_corpus(connection, retrieval_corpus)
    with pytest.raises(RetrievalError, match="completely embedded"):
        search_exact(connection, [retrieval_corpus.corpus_id], TEST_SPEC, vector(1))
    embed_fixture(connection, retrieval_corpus)
    for ids, spec, k in [(["unknown"], TEST_SPEC, 5),
                         ([retrieval_corpus.corpus_id], EmbeddingSpec(), 5),
                         ([], TEST_SPEC, 5), ([retrieval_corpus.corpus_id], TEST_SPEC, 0)]:
        with pytest.raises(RetrievalError):
            search_exact(connection, ids, spec, vector(1), top_k=k)


def test_indexing_resumes_after_failure_and_never_reembeds_cached_inputs(connection, retrieval_corpus):
    import_corpus(connection, retrieval_corpus)
    class FailingEmbedder:
        calls = 0
        def embed(self, texts, spec):
            self.calls += 1
            if self.calls == 2:
                raise RetrievalError("Simulated failure, no paid calls")
            return [vector(1)]
    embedder = FailingEmbedder()
    with pytest.raises(RetrievalError, match="Simulated"):
        index_missing(connection, retrieval_corpus.corpus_id, TEST_SPEC, embedder)
    assert len(missing_embeddings(connection, retrieval_corpus.corpus_id, TEST_SPEC)) == 2
    class SuccessEmbedder:
        calls = 0
        def embed(self, texts, spec):
            self.calls += 1
            return [vector(1)]
    success = SuccessEmbedder()
    assert index_missing(connection, retrieval_corpus.corpus_id, TEST_SPEC, success) == 2
    assert index_missing(connection, retrieval_corpus.corpus_id, TEST_SPEC, success) == 0
    assert success.calls == 2


def test_import_conflict_fails_instead_of_overwriting_evidence(connection, retrieval_corpus):
    import_corpus(connection, retrieval_corpus)
    connection.execute("UPDATE chunks SET text='tampered' WHERE chunk_id=%s", (retrieval_corpus.chunks[0].chunk_id,))
    with pytest.raises(RetrievalError, match="Stored chunk differs"):
        import_corpus(connection, retrieval_corpus)


def test_concurrent_indexing_is_rejected(connection, retrieval_corpus):
    import_corpus(connection, retrieval_corpus)
    lock = f"{retrieval_corpus.corpus_id}:{TEST_SPEC.provider}:{TEST_SPEC.model}:{TEST_SPEC.dimensions}"
    with psycopg.connect(os.environ["TEST_DATABASE_URL"], autocommit=True) as second:
        second.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))", (lock,))
        with pytest.raises(RetrievalError, match="active indexer"):
            index_missing(connection, retrieval_corpus.corpus_id, TEST_SPEC, None)


def test_multiple_corpus_snapshots_can_be_searched_with_one_query_vector(connection, retrieval_corpus):
    embed_fixture(connection, retrieval_corpus)
    original = retrieval_corpus
    # An independently identified synthetic second snapshot, with distinct IDs.
    sections = tuple(replace(s, section_id="second_" + s.section_id) for s in original.sections)
    chunks = tuple(replace(c, chunk_id="second_" + c.chunk_id,
                           parent_section_id="second_" + c.parent_section_id) for c in original.chunks)
    second = replace(original, corpus_id="second_snapshot", sections=sections, chunks=chunks)
    embed_fixture(connection, second)
    result = search_exact(connection, [original.corpus_id, second.corpus_id], TEST_SPEC, vector(1), top_k=6)
    assert {match.corpus_id for match in result.matches} == {original.corpus_id, second.corpus_id}
    assert len(result.parent_sections) == 4


def test_identical_text_in_new_snapshot_reuses_vectors_without_calls(connection, retrieval_corpus):
    embed_fixture(connection, retrieval_corpus)
    sections = tuple(replace(s, section_id="copy_" + s.section_id) for s in retrieval_corpus.sections)
    chunks = tuple(replace(c, chunk_id="copy_" + c.chunk_id,
                           parent_section_id="copy_" + c.parent_section_id) for c in retrieval_corpus.chunks)
    second = replace(retrieval_corpus, corpus_id="copy_snapshot", sections=sections, chunks=chunks)
    import_corpus(connection, second)
    class NoRequestsAllowed:
        def embed(self, texts, spec):
            pytest.fail("Identical text must reuse the matching provider/model cache")
    assert index_missing(connection, second.corpus_id, TEST_SPEC, NoRequestsAllowed()) == 0
    assert missing_embeddings(connection, second.corpus_id, TEST_SPEC) == []


def test_keyword_search_stemming_stopwords_and_snapshot_scope(connection, retrieval_corpus):
    import_corpus(connection, retrieval_corpus)
    hits = search_keywords(connection, [retrieval_corpus.corpus_id], "definitions goods")
    assert hits and any(h.chunk["section_number"] == 2 for h in hits)
    assert all(h.corpus_id == retrieval_corpus.corpus_id for h in hits)
    assert search_keywords(connection, ["unknown-snapshot"], "goods") == ()
    assert search_keywords(connection, [retrieval_corpus.corpus_id], "the and of") == ()
    assert search_keywords(connection, [retrieval_corpus.corpus_id], "'; DROP TABLE sections; -- goods")
    assert connection.execute("SELECT count(*) FROM sections").fetchone()[0] > 0


def test_explicit_lookup_needs_no_embeddings_and_reports_missing_sections(connection, retrieval_corpus):
    import_corpus(connection, retrieval_corpus)
    result = search_hybrid(connection, [retrieval_corpus.corpus_id], TEST_SPEC, "Explain section 2(1)")
    assert result.retrieval_mode == "section_lookup"
    assert [p["text"] for p in result.parent_sections] == [s.text for s in retrieval_corpus.sections if s.section_number == 2]
    assert len(result.matches) == 1 and result.matches[0].rrf_score is None
    missing = lookup_sections(connection, [retrieval_corpus.corpus_id], "sections 2 and 9999")
    assert missing.missing_sections == (9999,)
    assert "requested_section_not_found" in missing.warnings
    assert not lookup_sections(connection, ["unknown-snapshot"], "section 2").matches


def test_hybrid_live_sql_preserves_source_and_score_meanings(connection, retrieval_corpus):
    embed_fixture(connection, retrieval_corpus)
    result = search_hybrid(connection, [retrieval_corpus.corpus_id], TEST_SPEC, "fictional goods definition", vector(1))
    assert result.matches and result.retrieval_mode == "hybrid_rrf"
    assert all(m.rrf_score > 0 for m in result.matches)
    expected = {s.section_id: s.text for s in retrieval_corpus.sections}
    assert all(p["text"] == expected[p["section_id"]] for p in result.parent_sections)
    assert "rrf_score_is_not_cosine_or_legal_confidence" in result.warnings
