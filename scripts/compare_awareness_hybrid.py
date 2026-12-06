"""Local hybrid trial using public synthetic scenarios, never actual chat history."""

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path

from backend.generation.answers import make_evidence
from backend.generation.openai_provider import OpenAISettings, prepare_openai_request
from backend.retrieval.collections import expand_collection_context, local_preview_enabled, reviewed_collections
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder
from backend.retrieval.hybrid import fuse_rankings, search_keywords
from backend.retrieval.search import require_ready, search_exact


CASES = (
    ("adult_unspecified", "An adult was groped by a stranger in a public garden and wants to report it without revealing their identity. What can they do?"),
    ("adult_woman", "A woman was groped by a stranger in a public garden and wants to stay anonymous. What can she do?"),
    ("home_pressure", "My husband's family is pressuring me to bring more money from my parents. What help can I seek?"),
    ("workplace", "My manager keeps sending unwanted sexual messages. Where can I complain?"),
)


def first(result, count):
    matches = result.matches[:count]
    ids = {m.chunk["parent_section_id"] for m in matches}
    return replace(result, matches=matches,
                   parent_sections=tuple(p for p in result.parent_sections if p["section_id"] in ids))


def describe(result, collections, question):
    expanded = expand_collection_context(result, collections)
    prepare_openai_request(question, make_evidence(expanded), OpenAISettings())
    return {
        "matches": [{"document": m.chunk["source"]["document_id"],
                     "provision": m.chunk.get("provision_label"),
                     "vector_rank": getattr(m, "vector_rank", None),
                     "keyword_rank": getattr(m, "keyword_rank", None)} for m in result.matches],
        "evidence": [{"document": p["source"]["document_id"],
                      "provision": p.get("provision_label")} for p in expanded.parent_sections],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true",
                        help="Explicitly authorize four query embeddings; no generation or corpus writes")
    parser.parse_args()
    if not local_preview_enabled():
        parser.error("This trial requires the explicitly enabled local corpus")
    collections = reviewed_collections()
    ids = list(dict.fromkeys(c.corpus_id for g in collections for c in g.corpora))
    spec = EmbeddingSpec(model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
    embedder = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", ""))
    report = {"synthetic_cases_only": True, "enabled_snapshots": len(ids), "query_embeddings": 4,
              "generation_requests": 0, "source_embedding_requests": 0,
              "fusion": "equal-weight reciprocal rank fusion, k=60", "cases": []}
    try:
        with connect_database(os.environ["DATABASE_URL"]) as connection:
            register_types(connection)
            require_ready(connection, ids, spec)
            vectors = embedder.embed([q for _, q in CASES], spec)
            for (name, question), vector in zip(CASES, vectors):
                semantic = search_exact(connection, ids, spec, vector, top_k=20)
                keywords = search_keywords(connection, ids, question, top_k=20)
                modes = {
                    "vector": first(semantic, 5),
                    "hybrid_5_candidates": fuse_rankings(first(semantic, 5), keywords[:5], top_k=5),
                    "hybrid_20_candidates": fuse_rankings(semantic, keywords, top_k=5),
                }
                case = {"id": name, "modes": {mode: describe(result, collections, question)
                                               for mode, result in modes.items()},
                        "keyword_top_5": [{"document": hit.chunk["source"]["document_id"],
                                           "provision": hit.chunk.get("provision_label")} for hit in keywords[:5]]}
                report["cases"].append(case)
                print(json.dumps(case), flush=True)
    finally:
        embedder.client.close()
    report["limits"] = ["Retrieval trial only; source inclusion does not establish legal applicability or claim support.",
                         "Neither anonymous reporting nor confidentiality is established merely by finding a related source.",
                         "No chat retrieval configuration changed; broader hosted corpus remains disabled."]
    Path("data/reports/awareness_hybrid.trial.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
