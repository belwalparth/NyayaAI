"""Request-local clients around the existing reviewed Consumer Act pipeline."""

import os
import logging

from backend.answering import answer_question, consumer_collection, retrieve_question
from backend.api.contracts import QuestionRequest, QuestionResponse, public_response
from backend.generation.openai_provider import OpenAIGenerator, OpenAISettings
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts


class ServiceUnavailable(Exception):
    """Configuration is missing; no credentials or question text in the public error."""


class AnswerService:
    def answer(self, request: QuestionRequest) -> QuestionResponse:
        url, key = os.environ.get("DATABASE_URL", ""), os.environ.get("OPENAI_API_KEY", "")
        if not url.strip() or not key.strip():
            raise ServiceUnavailable()
        original, updates = consumer_collection()
        corpora = [original.corpus_id, *(c.corpus_id for c in updates)]
        spec = EmbeddingSpec(model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
        settings = OpenAISettings(model=os.environ.get("OPENAI_GENERATION_MODEL", "gpt-6-luna"),
                                  timeout_seconds=45)
        # Never share last_usage/last_rejected_output between concurrent visitors.
        embedder = OpenAIEmbedder(key)
        generator = OpenAIGenerator(settings, key)
        try:
            with connect_database(url) as connection:
                register_types(connection)
                result = retrieve_question(request.retrieval_query(), connection, corpora, spec, embedder,
                                           original=original, updates=updates)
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
    original, updates = consumer_collection()
    return {
        "active_domains": ["consumer"], "planned_domains": ["motor_traffic", "basic_rights", "rental"],
        "current_law_complete": False,
        "notice": "Selected national Consumer Act sources only; amendments, judgments and territorial "
                  "or transitional applicability may be missing. Legal information, not definitive legal advice.",
        "documents": [{"document_id": source.document_id, "title": source.title,
                       "url": source.source_url, "version_status": source.version_status,
                       "effective_date_status": source.effective_date_status,
                       "verified_at": source.verified_at}
                      for c in (original, *updates) for source in [c.sections[0].source]],
    }
