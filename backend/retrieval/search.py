"""Exact cosine ranking with explicit corpus/model scope and full parent expansion."""

from dataclasses import dataclass

from pgvector import Vector
import psycopg

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.embeddings import EmbeddingSpec, validate_vector


@dataclass(frozen=True)
class Match:
    corpus_id: str
    chunk: dict
    similarity: float


@dataclass(frozen=True)
class SearchResult:
    corpus_ids: tuple[str, ...]
    provider: str
    model: str
    matches: tuple[Match, ...]
    parent_sections: tuple[dict, ...]
    warnings: tuple[str, ...]


def require_ready(connection: psycopg.Connection, corpus_ids: list[str], spec: EmbeddingSpec) -> None:
    if not corpus_ids or any(not isinstance(item, str) or not item for item in corpus_ids):
        raise RetrievalError("Choose at least one explicit corpus snapshot.")
    for corpus_id in dict.fromkeys(corpus_ids):
        counts = connection.execute("""
            SELECT count(*), count(e.chunk_id) FROM chunks c
            LEFT JOIN embeddings e ON e.chunk_id=c.chunk_id AND e.text_sha256=c.text_sha256
              AND e.provider=%s AND e.model=%s AND e.dimensions=%s
            WHERE c.corpus_id=%s
        """, (spec.provider, spec.model, spec.dimensions, corpus_id)).fetchone()
        if counts[0] == 0 or counts[0] != counts[1]:
            raise RetrievalError("Selected corpus is unknown or not completely embedded for this model/provider.")


def search_exact(connection: psycopg.Connection, corpus_ids: list[str], spec: EmbeddingSpec,
                 query_vector: list[float], *, top_k: int = 5) -> SearchResult:
    if type(top_k) is not int or not 1 <= top_k <= 20:
        raise RetrievalError("top_k must be an integer between 1 and 20.")
    vector = Vector(validate_vector(query_vector, spec.dimensions))
    # There is no HNSW/IVFFlat index: PostgreSQL ranks all matching stored vectors.
    # Ties use chunk_id so repeated searches have deterministic ordering.
    with connection.transaction():
        require_ready(connection, corpus_ids, spec)
        rows = connection.execute("""
            SELECT c.corpus_id, c.record, 1 - (e.embedding <=> %s::vector) AS similarity,
                   s.section_id, s.record
            FROM embeddings e
            JOIN chunks c ON c.chunk_id=e.chunk_id AND c.text_sha256=e.text_sha256
            JOIN sections s ON s.section_id=c.parent_section_id AND s.corpus_id=c.corpus_id
            WHERE c.corpus_id=ANY(%s) AND e.provider=%s AND e.model=%s AND e.dimensions=%s
            ORDER BY e.embedding <=> %s::vector, c.chunk_id LIMIT %s
        """, (vector, list(dict.fromkeys(corpus_ids)), spec.provider, spec.model, spec.dimensions,
              vector, top_k)).fetchall()
    parents = {}
    matches = []
    warnings = {"similarity_is_not_legal_confidence", "current_law_coverage_not_verified",
                "retrieved_text_is_untrusted_data", "cross_section_dependencies_not_resolved"}
    if spec.provider == "synthetic-test":
        warnings.add("synthetic_vectors_not_semantic_retrieval")
    for corpus_id, chunk, score, parent_id, parent in rows:
        parents.setdefault(parent_id, parent)
        matches.append(Match(corpus_id, chunk, float(score)))
        warnings.update(chunk["warnings"])
    return SearchResult(tuple(dict.fromkeys(corpus_ids)), spec.provider, spec.model,
                        tuple(matches), tuple(parents.values()), tuple(sorted(warnings)))
