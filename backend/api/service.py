"""Request-local clients around the existing reviewed Consumer Act pipeline."""

import os
import logging
import psycopg
from hashlib import sha256
from psycopg.conninfo import conninfo_to_dict

from backend.answering import answer_question
from backend.api.contracts import QuestionRequest, QuestionResponse, public_response
from backend.generation.openai_provider import OpenAIGenerator, OpenAISettings
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.collections import (LOCAL_TOPICS, PUBLIC_TOPICS, local_preview_enabled,
    expanded_coverage_enabled, reviewed_collections, select_collections, search_collections)
from backend.retrieval.search import require_ready
from backend.retrieval.corpus import RetrievalError


def readiness() -> dict:
    """Protected, read-only retrieval preflight; no embeddings or generation calls."""
    url = os.environ.get("DATABASE_URL", "")
    if not url.strip():
        return {"ready": False, "code": "database_not_configured"}
    # Operator-only fingerprint excludes credentials; pooled/direct Neon hosts identify the same DB.
    try:
        info = conninfo_to_dict(url)
    except psycopg.Error:
        return {"ready": False, "code": "database_unreachable"}
    identity = sha256((info.get("host", "").replace("-pooler.", ".") + "/" + info.get("dbname", "")).encode()).hexdigest()
    def result(ready: bool, code: str) -> dict:
        return {"ready": ready, "code": code, "database_id": identity}
    try:
        selected = reviewed_collections()
        corpus_ids = list(dict.fromkeys(c.corpus_id for collection in selected for c in collection.corpora))
        with connect_database(url) as connection:
            present = connection.execute("""SELECT
                EXISTS(SELECT 1 FROM pg_extension WHERE extname='vector'),
                to_regclass('nyaya.documents') IS NOT NULL,
                to_regclass('nyaya.sections') IS NOT NULL,
                to_regclass('nyaya.chunks') IS NOT NULL,
                to_regclass('nyaya.embeddings') IS NOT NULL""").fetchone()
            if not present[0]:
                return result(False, "vector_missing")
            if not all(present[1:]):
                return result(False, "corpus_tables_missing")
            spec = EmbeddingSpec(model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
            require_ready(connection, corpus_ids, spec)
        return {**result(True, "ready"), "documents": len(corpus_ids)}
    except RetrievalError:
        return result(False, "corpus_not_ready")
    except (psycopg.Error, OSError):
        return result(False, "database_unreachable")


class ServiceUnavailable(Exception):
    """Configuration is missing; no credentials or question text in the public error."""


class AnswerService:
    def answer(self, request: QuestionRequest) -> QuestionResponse:
        url, key = os.environ.get("DATABASE_URL", ""), os.environ.get("OPENAI_API_KEY", "")
        if not url.strip() or not key.strip():
            raise ServiceUnavailable()
        available = reviewed_collections()
        selected = select_collections(request.topic, available)
        spec = EmbeddingSpec(model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
        settings = OpenAISettings(model=os.environ.get("OPENAI_GENERATION_MODEL", "gpt-6-luna"),
                                  timeout_seconds=45)
        # Never share last_usage/last_rejected_output between concurrent visitors.
        embedder = OpenAIEmbedder(key)
        generator = OpenAIGenerator(settings, key)
        try:
            with connect_database(url) as connection:
                register_types(connection)
                result = search_collections(request.retrieval_query(), connection, available, spec, embedder,
                                            preferred=selected if request.topic != "auto" else ())
            generated = answer_question(request.generation_question(), result, generator)
            response = public_response(generated)
            usage = generated.get("usage") or {}
            details = usage.get("input_tokens_details") or {}
            # Operational counts only: no question, answer, user identifier or provider payload.
            logging.getLogger("uvicorn.error").info(
                "answer_usage embedding_tokens=%s input_tokens=%s cached_tokens=%s cache_write_tokens=%s output_tokens=%s",
                token_counts([request.retrieval_query()], spec)[0], usage.get("input_tokens", 0),
                details.get("cached_tokens", 0), details.get("cache_write_tokens", 0), usage.get("output_tokens", 0))
            return response
        finally:
            embedder.client.close()
            generator.client.close()


def coverage() -> dict:
    collections = reviewed_collections()
    preview = local_preview_enabled()
    expanded = expanded_coverage_enabled()
    topics = LOCAL_TOPICS if expanded else PUBLIC_TOPICS
    active = {c.topic: c for c in collections}
    documents = {c.corpus_id: c.sections[0].source for collection in collections for c in collection.corpora}
    return {
        "local_preview": preview,
        "scope_notice": ("Renting sources include a nonbinding tenancy model; state/UT law and your agreement determine applicability. The Registration Act source remains unavailable pending its state-specific review."
                         if expanded else ""),
        "active_domains": list(active), "planned_domains": [t for t in topics if t not in active],
        "topics": [{"id": topic, "label": label, "available": topic in active,
                    "document_count": len(active[topic].corpora) if topic in active else 0}
                   for topic, label in topics.items()],
        "current_law_complete": False,
        "notice": "Selected reviewed national legal sources only; amendments, judgments and territorial "
                  "or transitional applicability may be missing. Legal information, not definitive legal advice.",
        "documents": [{"document_id": source.document_id, "title": source.title,
                       "url": source.source_url, "version_status": source.version_status,
                       "effective_date_status": source.effective_date_status,
                       "verified_at": source.verified_at}
                      for source in documents.values()],
    }
