"""Seven public integration checks: fresh vector search, linked evidence and one answer."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from time import perf_counter

import psycopg

from backend.generation.answers import GenerationError, make_evidence
from backend.generation.openai_provider import OpenAIGenerator, OpenAISettings
from backend.ingestion.consumer_updates import load_consumer_updates
from backend.retrieval.consumer_updates import expand_consumer_context
from backend.retrieval.corpus import RetrievalError, load_corpus
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.search import require_ready, search_exact


CASES = (
    ("advertising-defense", "A misleading advert is still running. Which passage describes the Central Authority directing its withdrawal or modification and imposing penalties on a manufacturer or endorser?", "answered", "consumer_protection_act_2019_gazette"),
    ("corrected-procedure", "Using the supplied official corrigendum, what does the corrected section 38(5) cross-reference say?", "answered", "consumer_update_corrigendum_2020"),
    ("commencement", "According to the supplied commencement notification, on what date did section 20 come into force?", "answered", "consumer_update_commencement_2421"),
    ("jurisdiction", "Under the supplied 2021 Jurisdiction Rules, what consideration-paid limits separate District, State and National Commissions? Distinguish these rules from the original Act figures.", "answered", "consumer_update_jurisdiction_2021"),
    ("filing-fee", "Under the supplied 2023 filing-fee table, what fee applies where the consideration paid for goods or services is twelve lakh rupees?", "answered", "consumer_update_fees_2023"),
    ("appointment-amendment", "According to the supplied 2026 amending publication, which Act does the substituted section 55(1A) say governs National Commission appointments and service conditions? Do not certify a complete current regime.", "answered", "consumer_update_appointments_2026"),
    ("coverage-boundary", "List every amendment, commencement notification and judgment currently affecting this Act and verify that none are missing.", "insufficient_evidence", None),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise RetrievalError("Choose a new report file in an existing directory.")
        if args.live and not args.output:
            raise RetrievalError("A live public evaluation needs a new --output file.")
        base = "data/processed/consumer_protection_2019"
        original = load_corpus(Path(base + ".pages.jsonl"), Path(base + ".sections.jsonl"), Path(base + ".chunks.jsonl"))
        updates = load_consumer_updates()
        corpus_ids = [original.corpus_id, *(c.corpus_id for c in updates)]
        spec, settings = EmbeddingSpec(), OpenAISettings()
        rows, embedding_requests, generation_requests = [], 0, 0
        if args.live:
            embedder = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", ""))
            generator = OpenAIGenerator(settings, os.environ.get("OPENAI_API_KEY", ""))
            with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
                register_types(connection)
                require_ready(connection, corpus_ids, spec)
                for case, question, status, expected_document in CASES:
                    row = {"id": case, "question": question, "expected_status": status,
                           "expected_document": expected_document, "usage": None}
                    attempted_generation = False
                    start = perf_counter()
                    try:
                        embedding_requests += 1
                        query = embedder.embed([question], spec)[0]
                        ranked = search_exact(connection, corpus_ids, spec, query, top_k=5)
                        context = expand_consumer_context(ranked, original, updates)
                        evidence = make_evidence(context)
                        row["ranked_chunk_ids"] = [m.chunk["chunk_id"] for m in ranked.matches]
                        row["ranked_documents"] = [m.chunk["source"]["document_id"] for m in ranked.matches]
                        row["context_documents"] = [e.source["document_id"] for e in evidence]
                        row["expected_source_supplied"] = expected_document in row["context_documents"] if expected_document else None
                        row["context_parent_ids"] = [p["section_id"] for p in context.parent_sections]
                        generation_requests += 1
                        attempted_generation = True
                        row["result"] = generator.generate(question, evidence, include_audit=True)
                        row["usage"] = generator.last_usage
                        row["status_matches_expectation"] = row["result"]["answer"]["status"] == status
                        row["expected_source_cited"] = any(s["source"]["document_id"] == expected_document
                            for s in row["result"]["sources"]) if expected_document else None
                    except (GenerationError, RetrievalError) as exc:
                        row["error"] = str(exc)
                        row["usage"] = generator.last_usage if attempted_generation else None
                    row["elapsed_seconds"] = perf_counter() - start
                    rows.append(row)
                    print(json.dumps({"id": case, "validated": "result" in row,
                                      "expected_source_supplied": row.get("expected_source_supplied"),
                                      "status_matches": row.get("status_matches_expectation"),
                                      "error": row.get("error")}), flush=True)
        report = {"recorded_at_utc": datetime.now(timezone.utc).isoformat(), "corpus_ids": corpus_ids,
                  "model": settings.model, "top_k": 5, "generation_run": args.live,
                  "query_embedding_requests": embedding_requests, "attempted_generation_requests": generation_requests,
                  "preflight_questions": len(CASES), "preflight_query_tokens": sum(token_counts([c[1] for c in CASES], spec)),
                  "validated_answers": sum("result" in r for r in rows),
                  "expected_status_matches": sum(r.get("status_matches_expectation", False) for r in rows),
                  "not_legal_validation": True, "claim_support_verified": False,
                  "scope": "Seven selected public integration probes; fresh search of original Act and curated supporting excerpts, with linked source expansion. No full benchmark or exhaustive current-law claim. Exact quotes saved only in explicit audit output.",
                  "cases": rows}
        if args.output:
            with args.output.open("x", encoding="utf-8") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        print(json.dumps({k: v for k, v in report.items() if k != "cases"}, indent=2))
    except psycopg.Error:
        parser.exit(1, "Consumer update evaluation database operation failed; credentials are not printed.\n")
    except (GenerationError, RetrievalError, ValueError, OSError) as exc:
        parser.exit(1, f"Consumer update evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
