"""PostgreSQL keyword search, explicit section lookup and visible rank fusion."""

from dataclasses import dataclass
import json
import re

import psycopg

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.embeddings import EmbeddingSpec
from backend.retrieval.search import SearchResult, search_exact


RRF_K = 60


@dataclass(frozen=True)
class KeywordHit:
    corpus_id: str
    chunk: dict
    parent: dict
    keyword_score: float


@dataclass(frozen=True)
class HybridMatch:
    corpus_id: str
    chunk: dict
    rrf_score: float | None
    vector_rank: int | None
    keyword_rank: int | None
    cosine_similarity: float | None
    keyword_score: float | None


@dataclass(frozen=True)
class HybridResult:
    corpus_ids: tuple[str, ...]
    provider: str
    model: str
    retrieval_mode: str
    matches: tuple[HybridMatch, ...]
    parent_sections: tuple[dict, ...]
    warnings: tuple[str, ...]
    requested_sections: tuple[int, ...] = ()
    missing_sections: tuple[int, ...] = ()


def _validate(question: str, corpus_ids: list[str], top_k: int) -> None:
    if not isinstance(question, str) or not question.strip() or len(question) > 100_000:
        raise RetrievalError("Provide a nonempty question of at most 100,000 characters.")
    if not corpus_ids or any(not isinstance(c, str) or not c for c in corpus_ids):
        raise RetrievalError("Choose at least one explicit corpus snapshot.")
    if type(top_k) is not int or not 1 <= top_k <= 20:
        raise RetrievalError("top_k must be an integer between 1 and 20.")


def explicit_sections(question: str) -> tuple[int, ...]:
    """Recognize explicit section references, never standalone prices/dates/counts."""
    if not isinstance(question, str) or len(question) > 100_000:
        raise RetrievalError("Invalid section-lookup question.")
    if re.search(r"\bsections?\s+[0-9]+\s*[-\u2013\u2014]\s*[0-9]+", question, re.I):
        raise RetrievalError("Section ranges are not supported; list section numbers explicitly.")
    groups = re.findall(r"\bsections?\s+([0-9]{1,4}(?:\s*(?:,|and|&)\s*[0-9]{1,4})*)\b", question, re.I)
    numbers = tuple(dict.fromkeys(int(n) for group in groups for n in re.findall(r"[0-9]+", group)))
    if any(n < 1 for n in numbers) or len(numbers) > 20:
        raise RetrievalError("Use one to twenty positive explicit section numbers.")
    return numbers


def search_keywords(connection: psycopg.Connection, corpus_ids: list[str], question: str,
                    *, top_k: int = 5) -> tuple[KeywordHit, ...]:
    _validate(question, corpus_ids, top_k)
    # OR permits partial matches in natural-language questions; English stemming
    # and stop-word removal remain PostgreSQL's job. No user tsquery syntax runs.
    terms = list(dict.fromkeys(re.findall(r"[A-Za-z0-9]+", question.lower())))
    if not terms:
        return ()
    rows = connection.execute("""
        WITH q AS (SELECT websearch_to_tsquery('english', %s) AS query)
        SELECT c.corpus_id, c.record, s.record,
               ts_rank_cd(to_tsvector('english', c.text), q.query, 34) AS keyword_score
        FROM chunks c JOIN sections s ON s.section_id=c.parent_section_id AND s.corpus_id=c.corpus_id
        CROSS JOIN q
        WHERE c.corpus_id=ANY(%s) AND to_tsvector('english', c.text) @@ q.query
        ORDER BY keyword_score DESC, c.chunk_id LIMIT %s
    """, (" OR ".join(terms), list(dict.fromkeys(corpus_ids)), top_k)).fetchall()
    return tuple(KeywordHit(corpus_id, chunk, parent, float(score)) for corpus_id, chunk, parent, score in rows)


def fuse_rankings(vector: SearchResult, keywords: tuple[KeywordHit, ...], *, top_k: int = 5) -> HybridResult:
    _validate("rank fusion", list(vector.corpus_ids), top_k)
    candidates = {}
    parents = {p["section_id"]: p for p in vector.parent_sections}
    for rank, match in enumerate(vector.matches, 1):
        key = (match.corpus_id, match.chunk["chunk_id"])
        if key not in candidates:
            candidates[key] = {"chunk": match.chunk, "corpus_id": match.corpus_id,
                               "vector_rank": rank, "keyword_rank": None,
                               "cosine_similarity": match.similarity, "keyword_score": None,
                               "rrf_score": 1 / (RRF_K + rank)}
    seen_keywords = set()
    for rank, hit in enumerate(keywords, 1):
        if hit.corpus_id not in vector.corpus_ids:
            raise RetrievalError("Keyword candidates are outside the selected snapshots.")
        key = (hit.corpus_id, hit.chunk["chunk_id"])
        if key in seen_keywords:
            continue
        seen_keywords.add(key)
        parents[hit.parent["section_id"]] = hit.parent
        if key not in candidates:
            candidates[key] = {"chunk": hit.chunk, "corpus_id": hit.corpus_id,
                               "vector_rank": None, "keyword_rank": None,
                               "cosine_similarity": None, "keyword_score": None, "rrf_score": 0.0}
        row = candidates[key]
        if json.dumps(row["chunk"], sort_keys=True) != json.dumps(hit.chunk, sort_keys=True):
            raise RetrievalError("Ranked candidates disagree on stored source text.")
        row["keyword_rank"], row["keyword_score"] = rank, hit.keyword_score
        row["rrf_score"] += 1 / (RRF_K + rank)
    ranked = sorted(candidates.values(), key=lambda r: (-r["rrf_score"], r["corpus_id"], r["chunk"]["chunk_id"]))[:top_k]
    matches = tuple(HybridMatch(**row) for row in ranked)
    expanded = {m.chunk["parent_section_id"]: parents[m.chunk["parent_section_id"]] for m in matches}
    warnings = set(vector.warnings) | {"rrf_score_is_not_cosine_or_legal_confidence", "keyword_search_is_english_only"}
    for match in matches:
        warnings.update(match.chunk["warnings"])
    return HybridResult(vector.corpus_ids, vector.provider, vector.model, "hybrid_rrf", matches,
                        tuple(expanded.values()), tuple(sorted(warnings)))


def lookup_sections(connection: psycopg.Connection, corpus_ids: list[str], question: str,
                    *, top_k: int = 5) -> HybridResult:
    _validate(question, corpus_ids, top_k)
    requested = explicit_sections(question)
    if not requested:
        raise RetrievalError("Section lookup needs an explicit reference such as section 35.")
    rows = connection.execute("""
        SELECT c.corpus_id, c.record, s.record
        FROM sections s JOIN chunks c ON c.parent_section_id=s.section_id AND c.corpus_id=s.corpus_id
        WHERE s.corpus_id=ANY(%s) AND s.section_number=ANY(%s)
        ORDER BY array_position(%s::integer[], s.section_number), s.section_id,
                 (c.record->>'chunk_index')::integer, c.chunk_id
    """, (list(dict.fromkeys(corpus_ids)), list(requested), list(requested))).fetchall()
    unique = {}
    for corpus_id, chunk, parent in rows:
        unique.setdefault(parent["section_id"], (corpus_id, chunk, parent))
    selected = list(unique.values())[:top_k]
    found = {parent["section_number"] for _, _, parent in unique.values()}
    missing = tuple(n for n in requested if n not in found)
    warnings = {"explicit_section_lookup_not_semantic_retrieval", "current_law_coverage_not_verified",
                "cross_section_dependencies_not_resolved", "retrieved_text_is_untrusted_data"}
    if missing:
        warnings.add("requested_section_not_found")
    if len(unique) > top_k:
        warnings.add("section_results_limited_by_top_k")
    if len(unique) > len(found):
        warnings.add("section_number_exists_in_multiple_selected_sources")
    for _, chunk, _ in selected:
        warnings.update(chunk["warnings"])
    return HybridResult(tuple(dict.fromkeys(corpus_ids)), "local", "section-number", "section_lookup",
                        tuple(HybridMatch(c, chunk, None, None, None, None, None) for c, chunk, _ in selected),
                        tuple(parent for _, _, parent in selected), tuple(sorted(warnings)), requested, missing)


def search_hybrid(connection: psycopg.Connection, corpus_ids: list[str], spec: EmbeddingSpec,
                  question: str, query_vector: list[float] | None = None, *, top_k: int = 5) -> HybridResult:
    _validate(question, corpus_ids, top_k)
    if explicit_sections(question):
        return lookup_sections(connection, corpus_ids, question, top_k=top_k)
    if query_vector is None:
        raise RetrievalError("Hybrid semantic search requires a query vector.")
    vector = search_exact(connection, corpus_ids, spec, query_vector, top_k=top_k)
    keywords = search_keywords(connection, corpus_ids, question, top_k=top_k)
    return fuse_rankings(vector, keywords, top_k=top_k)
