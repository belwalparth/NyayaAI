"""Server-approved legal collections: one vector search, optional topic restriction."""

from dataclasses import asdict, dataclass, replace
import json
from typing import Literal

import psycopg

from backend.answering import consumer_collection, retrieve_question
from backend.retrieval.consumer_updates import expand_consumer_context
from backend.retrieval.corpus import Corpus, RetrievalError
from backend.retrieval.embeddings import Embedder, EmbeddingSpec
from backend.retrieval.search import SearchResult


Topic = Literal["auto", "consumer", "motor_traffic", "basic_rights", "rental", "criminal"]
TOPICS = {"consumer": "Consumer rights", "motor_traffic": "Motor & traffic",
          "basic_rights": "Basic rights", "rental": "Rental housing", "criminal": "Criminal laws"}


class TopicUnavailable(ValueError):
    """A requested topic has no approved collection; reject before paid work."""


@dataclass(frozen=True)
class LegalCollection:
    topic: str
    corpora: tuple[Corpus, ...]
    consumer_links: bool = False

    def __post_init__(self):
        if self.topic not in TOPICS or not self.corpora:
            raise RetrievalError("A legal collection needs a reviewed topic and sources.")
        if self.consumer_links and self.topic != "consumer":
            raise RetrievalError("Consumer links cannot be applied to another legal topic.")


def reviewed_collections() -> tuple[LegalCollection, ...]:
    """Only activate a collection after its ingestion, indexing and review checkpoint."""
    original, updates = consumer_collection()
    return (LegalCollection("consumer", (original, *updates), consumer_links=True),)


def select_collections(topic: Topic, available: tuple[LegalCollection, ...]) -> tuple[LegalCollection, ...]:
    if len({c.topic for c in available}) != len(available):
        raise RetrievalError("Duplicate topic registrations are not allowed.")
    selected = available if topic == "auto" else tuple(c for c in available if c.topic == topic)
    if not selected:
        raise TopicUnavailable("This topic has no reviewed sources yet.")
    return selected


def expand_collection_context(result: SearchResult, collections: tuple[LegalCollection, ...]) -> SearchResult:
    corpora = {c.corpus_id: c for collection in collections for c in collection.corpora}
    if set(result.corpus_ids) != set(corpora):
        raise RetrievalError("Retrieval scope differs from the approved collection selection.")
    available = {p.section_id: asdict(p) for c in corpora.values() for p in c.sections}
    for parent in result.parent_sections:
        expected = available.get(parent["section_id"])
        if expected is None or json.dumps(parent, sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise RetrievalError("Retrieved evidence differs from its reviewed source record.")
    parents = {p["section_id"]: p for p in result.parent_sections}
    warnings = set(result.warnings)
    for collection in collections:
        if not collection.consumer_links:
            continue
        ids = {c.corpus_id for c in collection.corpora}
        section_ids = {p.section_id for c in collection.corpora for p in c.sections}
        scoped = replace(result, corpus_ids=tuple(c.corpus_id for c in collection.corpora),
                         matches=tuple(m for m in result.matches if m.corpus_id in ids),
                         parent_sections=tuple(p for p in result.parent_sections if p["section_id"] in section_ids))
        expanded = expand_consumer_context(scoped, collection.corpora[0], collection.corpora[1:])
        parents.update({p["section_id"]: p for p in expanded.parent_sections})
        warnings.update(expanded.warnings)
    return replace(result, parent_sections=tuple(parents.values()), warnings=tuple(sorted(warnings)))


def search_collections(question: str, connection: psycopg.Connection,
                       collections: tuple[LegalCollection, ...], spec: EmbeddingSpec,
                       embedder: Embedder, *, top_k: int = 5) -> SearchResult:
    ids = list(dict.fromkeys(c.corpus_id for collection in collections for c in collection.corpora))
    # Rank chunks across selected collections together, using one query embedding.
    result = retrieve_question(question, connection, ids, spec, embedder, top_k=top_k)
    return expand_collection_context(result, collections)
