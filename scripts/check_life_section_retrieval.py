"""Explicit local-only smoke probes; public synthetic questions, no answer-quality score."""

import argparse
import json
import os
from pathlib import Path

from backend.generation.answers import make_evidence
from backend.generation.openai_provider import OpenAISettings, prepare_openai_request
from backend.retrieval.collections import local_preview_enabled, reviewed_collections, search_collections, select_collections
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder


# Deliberately include questions outside the chosen navigation section.
CASES = (
    ("workplace", "women_safety", "My manager keeps sending unwanted sexual messages. Where can I complain?", "posh_2013"),
    ("home_pressure", "women_safety", "My husband's family is pressuring me to bring more money from my parents. What help can I seek?", "domestic_violence_2005"),
    ("child_reporting", "criminal", "A child told me about sexual abuse. Who can I report it to?", "pocso_2012"),
    ("rent", "rental", "Does a lease for more than one year need registration?", "transfer_property_1882"),
    ("digital", "cyber_digital", "Someone is impersonating me online to cheat people. What does the law say?", "it_2000"),
    ("police", "criminal", "Police refused to record my complaint about a cognizable offence. What can I do?", "bnss_2023"),
    ("wrong_section", "consumer", "Do I need to wear a helmet while riding a motorcycle?", "motor_vehicles_1988_historical"),
    ("overlap", "consumer", "My manager keeps sending unwanted sexual messages. Where can I complain?", "posh_2013"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True,
                        help="Authorize eight query embeddings; no generation or corpus writes")
    args = parser.parse_args()
    if not args.live or not local_preview_enabled():
        parser.error("Requires explicitly enabled local corpus preview")
    collections = reviewed_collections()
    spec = EmbeddingSpec(model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
    embedder = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", ""))
    report = {"synthetic_questions_only": True, "source_embeddings_created": 0,
              "query_embedding_requests": 0, "generation_requests": 0, "cases": []}
    try:
        with connect_database(os.environ["DATABASE_URL"]) as connection:
            register_types(connection)
            for name, topic, question, expected in CASES:
                vector = embedder.embed([question], spec)[0]
                report["query_embedding_requests"] += 1
                class FixedEmbedding:
                    def embed(self, texts, requested_spec):
                        assert texts == [question] and requested_spec == spec
                        return [vector]
                modes = {}
                scopes = []
                for mode, preferred in (("auto", ()), (topic, select_collections(topic, collections))):
                    result = search_collections(question, connection, collections, spec, FixedEmbedding(), preferred=preferred)
                    # Exercise the actual evidence preparation/input-size guard without a generation request.
                    prepare_openai_request(question, make_evidence(result), OpenAISettings())
                    scopes.append(set(result.corpus_ids))
                    modes[mode] = {"matches": [{"document": m.chunk["source"]["document_id"],
                                               "provision": m.chunk.get("provision_label"),
                                               "cosine_similarity": m.similarity} for m in result.matches],
                                   "evidence": [{"document": p["source"]["document_id"],
                                                 "provision": p.get("provision_label")} for p in result.parent_sections],
                                   "expected_document_present": any(p["source"]["document_id"] == expected for p in result.parent_sections),
                                   "warnings": list(result.warnings)}
                report["cases"].append({"id": name, "section": topic, "same_enabled_scope": scopes[0] == scopes[1],
                                        "corpus_snapshots": len(scopes[0]), "modes": modes})
    finally:
        embedder.client.close()
    report["limits"] = ["Evidence inclusion is not legal accuracy or answer quality.",
                         "Curated context links are incomplete; missing support must still cause clarification or abstention.",
                         "Source version and current-law limitations remain; broader hosted coverage is disabled."]
    Path("data/reports/life_sections.retrieval.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"requests": report["query_embedding_requests"], "cases": [
        {"id": case["id"], "scope": case["corpus_snapshots"], "expected_in_both": all(m["expected_document_present"] for m in case["modes"].values())}
        for case in report["cases"]]}))


if __name__ == "__main__":
    main()
