"""Server-enabled sources: one global vector search, optional section preference."""

from dataclasses import asdict, dataclass, replace
from functools import lru_cache
import json
import os
from pathlib import Path
from typing import Literal

import psycopg
from psycopg.conninfo import conninfo_to_dict

from backend.answering import consumer_collection, retrieve_question
from backend.retrieval.consumer_updates import expand_consumer_context
from backend.retrieval.corpus import Corpus, RetrievalError
from backend.retrieval.embeddings import Embedder, EmbeddingSpec
from backend.retrieval.search import SearchResult
from backend.retrieval.supporting_context import add_supporting_context
from backend.retrieval.source_scope import exclusion_reason, require_answer_source


Topic = Literal["auto", "consumer", "motor_traffic", "basic_rights", "rental", "criminal",
                "women_safety", "cyber_digital"]
TOPICS = {"consumer": "Consumer rights", "motor_traffic": "Motor & traffic",
          "basic_rights": "Basic rights", "rental": "Rental housing", "criminal": "Criminal laws"}
PUBLIC_TOPICS = dict(TOPICS)
TOPICS.update(women_safety="Women's Safety & Rights", cyber_digital="Cyber & Digital Life")
LOCAL_TOPICS = {"consumer": "Shopping & Services", "motor_traffic": "Roads & Travel",
                "rental": "Home & Renting", "women_safety": "Women's Safety & Rights",
                "cyber_digital": "Cyber & Digital Life", "criminal": "Rights & Police"}
PRODUCTION_RELEASE = "everyday-2026-12-09"
RELEASE_PATH = Path("data/release.json")


def production_release_enabled() -> bool:
    """An explicit, bundled production release; never relax the local-preview guard."""
    release = os.environ.get("API_CORPUS_RELEASE", "")
    if not release:
        return False
    if release != PRODUCTION_RELEASE:
        raise RetrievalError("Unknown production corpus release.")
    try:
        manifest = json.loads(RELEASE_PATH.read_text(encoding="utf-8"))
        if manifest["release"] != release or len(manifest["corpus_ids"]) != 52 or manifest["chunks"] != 471:
            raise RetrievalError("Production corpus release manifest differs from the approved bundle.")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RetrievalError("Production corpus release requires its verified evidence bundle.") from exc
    return True


def expanded_coverage_enabled() -> bool:
    return production_release_enabled() or local_preview_enabled()


def local_preview_enabled() -> bool:
    """Opt in only against a local database, never on hosted deployment runtimes."""
    if os.environ.get("API_ENABLE_LOCAL_CORPUS", "0") != "1":
        return False
    try:
        host = conninfo_to_dict(os.environ.get("DATABASE_URL", "")).get("host", "")
    except psycopg.Error as exc:
        raise RetrievalError("Local corpus preview requires a configured local database.") from exc
    if host not in {"db", "localhost", "127.0.0.1", "::1"} or os.environ.get("RENDER") or os.environ.get("VERCEL"):
        raise RetrievalError("Local corpus preview is restricted to local PostgreSQL and local runtimes.")
    return True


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
        for corpus in self.corpora:
            for parent in corpus.sections:
                require_answer_source(parent.source.document_id, parent.source.sha256)


def reviewed_collections() -> tuple[LegalCollection, ...]:
    """Consumer by default; explicit local preview or bundled release adds sources."""
    if expanded_coverage_enabled():
        collections = _local_collections()
        if production_release_enabled():
            manifest = json.loads(RELEASE_PATH.read_text(encoding="utf-8"))
            corpora = {c.corpus_id: c for group in collections for c in group.corpora}
            if set(corpora) != set(manifest["corpus_ids"]) or sum(len(c.chunks) for c in corpora.values()) != manifest["chunks"]:
                raise RetrievalError("Loaded sources differ from the approved production release.")
        return collections
    original, updates = consumer_collection()
    return (LegalCollection("consumer", (original, *updates), consumer_links=True),)


@lru_cache(maxsize=1)
def _local_collections() -> tuple[LegalCollection, ...]:
    """Load pinned evidence once, retaining source exclusions and citation checks."""
    from backend.ingestion.awareness import load_awareness_corpora
    from backend.ingestion.everyday import TOPICS as EVERYDAY_TOPICS, load_everyday_corpora

    original, updates = consumer_collection()
    corpora = (*load_awareness_corpora(for_indexing=True),
               *load_awareness_corpora(Path("data/raw/awareness/rights_police.manifest.json"), for_indexing=True))
    corpora = tuple(c for c in corpora if not any(
        exclusion_reason(p.source.document_id, p.source.sha256) for p in c.sections))
    everyday = load_everyday_corpora()
    def extra(topic):
        return tuple(c for c in everyday if topic in EVERYDAY_TOPICS[c.sections[0].source.document_id])
    def choose(predicate):
        return tuple(c for c in corpora if predicate(c.sections[0].source.document_id))
    rights = {"constitution", "bns_2023", "bnss_2023", "bsa_2023", "legal_services_1987"}
    women = {"posh_2013", "posh_rules_2013", "domestic_violence_2005", "domestic_violence_rules_2006",
             "pocso_2012", "pocso_rules_2020", "bns_2023", "bnss_2023", "legal_services_1987"}
    cyber = {"it_2000", "cyber_dos_donts", "bns_2023", "bnss_2023", "bsa_2023", "pocso_2012", "pocso_rules_2020"}
    return (LegalCollection("consumer", (original, *updates, *extra("consumer")), consumer_links=True),
            LegalCollection("motor_traffic", (*choose(lambda name: name.startswith("motor_")), *extra("motor_traffic"))),
            LegalCollection("rental", (*choose(lambda name: name in {"transfer_property_1882", "registration_1908"}), *extra("rental"))),
            LegalCollection("women_safety", (*choose(lambda name: name in women), *extra("women_safety"))),
            LegalCollection("cyber_digital", (*choose(lambda name: name in cyber), *extra("cyber_digital"))),
            LegalCollection("criminal", (*choose(lambda name: name in rights), *extra("criminal"))))


def select_collections(topic: Topic, available: tuple[LegalCollection, ...]) -> tuple[LegalCollection, ...]:
    """Validate navigation and select its preference group, not the search scope."""
    if len({c.topic for c in available}) != len(available):
        raise RetrievalError("Duplicate topic registrations are not allowed.")
    selected = available if topic == "auto" else tuple(c for c in available if c.topic == topic)
    if not selected and topic == "basic_rights":
        # Preserve old saved topic IDs while the local selector uses life sections.
        selected = tuple(c for c in available if c.topic == "criminal")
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
    expanded = replace(result, parent_sections=tuple(parents.values()), warnings=tuple(sorted(warnings)))
    return add_supporting_context(expanded, tuple(available.values()))


def search_collections(question: str, connection: psycopg.Connection,
                       collections: tuple[LegalCollection, ...], spec: EmbeddingSpec,
                       embedder: Embedder, *, top_k: int = 5,
                       preferred: tuple[LegalCollection, ...] = ()) -> SearchResult:
    if type(top_k) is not int or not 1 <= top_k <= 20:
        raise RetrievalError("top_k must be an integer between 1 and 20.")
    ids = list(dict.fromkeys(c.corpus_id for collection in collections for c in collection.corpora))
    preferred_ids = {c.corpus_id for collection in preferred for c in collection.corpora}
    if not preferred_ids.issubset(ids):
        raise RetrievalError("Section preference must use enabled sources.")
    # A small preference can resolve close matches, never exclude another section.
    # Keep original cosine similarities; the preference is not legal confidence.
    result = retrieve_question(question, connection, ids, spec, embedder, top_k=20)
    matches = tuple(sorted(result.matches, key=lambda m: (
        -(m.similarity + (0.01 if m.corpus_id in preferred_ids else 0)), m.chunk["chunk_id"])))[:top_k]
    parent_ids = {m.chunk["parent_section_id"] for m in matches}
    result = replace(result, matches=matches,
                     parent_sections=tuple(p for p in result.parent_sections if p["section_id"] in parent_ids))
    return expand_collection_context(result, collections)
