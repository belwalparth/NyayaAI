"""Shared retrieval/answer flow for the CLI and HTTP boundary; no conversation storage."""

from functools import lru_cache
from pathlib import Path
from typing import Protocol

import psycopg

from backend.generation.answers import Evidence, make_evidence
from backend.ingestion.consumer_updates import load_consumer_updates
from backend.retrieval.consumer_updates import expand_consumer_context
from backend.retrieval.corpus import Corpus, load_corpus
from backend.retrieval.embeddings import Embedder, EmbeddingSpec
from backend.retrieval.search import SearchResult, require_ready, search_exact


class Generator(Protocol):
    def generate(self, question: str, evidence: tuple[Evidence, ...]) -> dict: ...


@lru_cache(maxsize=1)
def consumer_collection() -> tuple[Corpus, tuple[Corpus, ...]]:
    """Cache only immutable, checksum-verified public documents, never user input."""
    base = Path(__file__).resolve().parent.parent / "data/processed/consumer_protection_2019"
    original = load_corpus(Path(str(base) + ".pages.jsonl"), Path(str(base) + ".sections.jsonl"),
                           Path(str(base) + ".chunks.jsonl"))
    return original, load_consumer_updates()


def retrieve_question(question: str, connection: psycopg.Connection, corpus_ids: list[str],
                      spec: EmbeddingSpec, embedder: Embedder, *, top_k: int = 5,
                      original: Corpus | None = None, updates: tuple[Corpus, ...] = ()) -> SearchResult:
    # Readiness precedes the paid embedding request. No automatic re-indexing.
    require_ready(connection, corpus_ids, spec)
    vector = embedder.embed([question], spec)[0]
    result = search_exact(connection, corpus_ids, spec, vector, top_k=top_k)
    return expand_consumer_context(result, original, updates) if original is not None else result


def answer_question(question: str, result: SearchResult, generator: Generator) -> dict:
    return generator.generate(question, make_evidence(result))
