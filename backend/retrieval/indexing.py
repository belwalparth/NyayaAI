"""Resumable indexing; successful embeddings are saved before the next request."""

import psycopg

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.database import cached_embedding, missing_embeddings, save_embedding
from backend.retrieval.embeddings import Embedder, EmbeddingSpec, token_counts, validate_vector


def index_missing(connection: psycopg.Connection, corpus_id: str, spec: EmbeddingSpec,
                  embedder: Embedder) -> int:
    # Session lock prevents concurrent indexers from paying for the same pending
    # inputs. A failed process releases the lock when its connection closes.
    lock_key = f"{corpus_id}:{spec.provider}:{spec.model}:{spec.dimensions}"
    locked = connection.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 0))", (lock_key,)).fetchone()[0]
    if not locked:
        raise RetrievalError("This corpus/model already has an active indexer.")
    try:
        pending = missing_embeddings(connection, corpus_id, spec)
        counts = token_counts([text for _, text in pending], spec)
        saved = 0
        for (chunk_id, text), count in zip(pending, counts):
            cached = cached_embedding(connection, text, spec)
            if cached is not None:
                save_embedding(connection, chunk_id, text, spec, cached[0], cached[1])
                continue
            vectors = embedder.embed([text], spec)
            if len(vectors) != 1:
                raise RetrievalError("Provider returned an inconsistent embedding count.")
            vector = validate_vector(vectors[0], spec.dimensions)
            save_embedding(connection, chunk_id, text, spec, vector, count)
            saved += 1
        return saved
    finally:
        connection.execute("SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (lock_key,))
