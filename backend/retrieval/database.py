"""Four explicit tables and parameterized SQL; no ORM or migration framework."""

from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
import json
import re
from typing import Iterator

from pgvector import Vector
from pgvector.psycopg import register_vector
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from backend.retrieval.corpus import Corpus, RetrievalError
from backend.retrieval.embeddings import EmbeddingSpec, validate_vector


# Version 1. SQL stays visible here and is copied into the image with Python code.
SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    corpus_id text PRIMARY KEY,
    source jsonb NOT NULL,
    page_records_sha256 text NOT NULL,
    chunking_version text NOT NULL
);
CREATE TABLE IF NOT EXISTS sections (
    section_id text PRIMARY KEY,
    corpus_id text NOT NULL REFERENCES documents(corpus_id),
    section_number integer CHECK (section_number > 0),
    text text NOT NULL,
    record jsonb NOT NULL,
    UNIQUE (section_id, corpus_id)
);
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id text PRIMARY KEY,
    corpus_id text NOT NULL REFERENCES documents(corpus_id),
    parent_section_id text NOT NULL,
    text text NOT NULL,
    text_sha256 text NOT NULL,
    record jsonb NOT NULL,
    FOREIGN KEY (parent_section_id, corpus_id) REFERENCES sections(section_id, corpus_id),
    UNIQUE (chunk_id, text_sha256)
);
CREATE TABLE IF NOT EXISTS embeddings (
    chunk_id text NOT NULL,
    text_sha256 text NOT NULL,
    provider text NOT NULL CHECK (provider IN ('openai', 'synthetic-test')),
    model text NOT NULL,
    dimensions integer NOT NULL CHECK (dimensions = 1536),
    input_tokens integer NOT NULL CHECK (input_tokens > 0),
    embedding vector(1536) NOT NULL CHECK (vector_norm(embedding) > 0),
    PRIMARY KEY (chunk_id, provider, model, dimensions),
    FOREIGN KEY (chunk_id, text_sha256) REFERENCES chunks(chunk_id, text_sha256)
);
"""


def text_hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


@contextmanager
def connect_database(url: str, *, schema: str = "nyaya") -> Iterator[psycopg.Connection]:
    if not url.strip():
        raise RetrievalError("Set DATABASE_URL in the runtime environment.")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", schema):
        raise RetrievalError("Invalid database schema name.")
    # Autocommit avoids idle transactions during network calls. Multi-row corpus
    # imports use an explicit transaction below, so validation failures roll back.
    with psycopg.connect(url, autocommit=True, connect_timeout=10) as connection:
        connection.execute("SET statement_timeout = '15s'")
        connection.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema)))
        yield connection


def initialize_database(connection: psycopg.Connection, *, schema: str = "nyaya") -> None:
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", schema):
        raise RetrievalError("Invalid database schema name.")
    with connection.transaction():
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
        connection.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))
        connection.execute(SCHEMA)
    register_vector(connection)


def register_types(connection: psycopg.Connection) -> None:
    register_vector(connection)


def import_corpus(connection: psycopg.Connection, corpus: Corpus) -> None:
    first = corpus.sections[0]
    with connection.transaction():
        document = (corpus.corpus_id, Jsonb(asdict(first.source)), first.page_records_sha256,
                    first.chunking_version)
        connection.execute("INSERT INTO documents VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", document)
        existing = connection.execute("SELECT source, page_records_sha256, chunking_version FROM documents WHERE corpus_id=%s",
                                      (corpus.corpus_id,)).fetchone()
        if existing != (asdict(first.source), first.page_records_sha256, first.chunking_version):
            raise RetrievalError("Stored corpus identity conflicts with imported provenance.")
        for section in corpus.sections:
            record = json.loads(json.dumps(asdict(section)))
            connection.execute("INSERT INTO sections VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                               (section.section_id, corpus.corpus_id, section.section_number,
                                section.text, Jsonb(record)))
            saved = connection.execute("SELECT corpus_id, section_number, text, record FROM sections WHERE section_id=%s", (section.section_id,)).fetchone()
            if saved != (corpus.corpus_id, section.section_number, section.text, record):
                raise RetrievalError("Stored section differs from imported evidence.")
        for chunk in corpus.chunks:
            record = json.loads(json.dumps(asdict(chunk)))
            connection.execute("INSERT INTO chunks VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                               (chunk.chunk_id, corpus.corpus_id, chunk.parent_section_id,
                                chunk.text, text_hash(chunk.text), Jsonb(record)))
            saved = connection.execute("SELECT corpus_id, parent_section_id, text, text_sha256, record FROM chunks WHERE chunk_id=%s", (chunk.chunk_id,)).fetchone()
            if saved != (corpus.corpus_id, chunk.parent_section_id, chunk.text, text_hash(chunk.text), record):
                raise RetrievalError("Stored chunk differs from imported evidence.")


def missing_embeddings(connection: psycopg.Connection, corpus_id: str, spec: EmbeddingSpec) -> list[tuple[str, str]]:
    return connection.execute("""
        SELECT c.chunk_id, c.text FROM chunks c
        LEFT JOIN embeddings e ON e.chunk_id=c.chunk_id AND e.text_sha256=c.text_sha256
          AND e.provider=%s AND e.model=%s AND e.dimensions=%s
        WHERE c.corpus_id=%s AND e.chunk_id IS NULL ORDER BY c.chunk_id
    """, (spec.provider, spec.model, spec.dimensions, corpus_id)).fetchall()


def save_embedding(connection: psycopg.Connection, chunk_id: str, text: str, spec: EmbeddingSpec,
                   vector: list[float], input_tokens: int) -> None:
    if type(input_tokens) is not int or input_tokens < 1:
        raise RetrievalError("Embedding input token count must be a positive integer.")
    values = validate_vector(vector, spec.dimensions)
    stored = connection.execute("SELECT text, text_sha256 FROM chunks WHERE chunk_id=%s", (chunk_id,)).fetchone()
    if stored != (text, text_hash(text)):
        raise RetrievalError("Embedding input does not match the stored chunk text and fingerprint.")
    connection.execute("""
        INSERT INTO embeddings VALUES (%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (chunk_id, provider, model, dimensions) DO NOTHING
    """, (chunk_id, text_hash(text), spec.provider, spec.model, spec.dimensions, input_tokens, Vector(values)))


def cached_embedding(connection: psycopg.Connection, text: str, spec: EmbeddingSpec) -> tuple[list[float], int] | None:
    """Reuse exact text across chunk IDs/snapshots, never across models/providers."""
    row = connection.execute("""
        SELECT embedding, input_tokens FROM embeddings
        WHERE text_sha256=%s AND provider=%s AND model=%s AND dimensions=%s
        ORDER BY chunk_id LIMIT 1
    """, (text_hash(text), spec.provider, spec.model, spec.dimensions)).fetchone()
    return (row[0].to_list(), row[1]) if row else None
