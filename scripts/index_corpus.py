"""Default: offline token/cost estimate. Import or paid indexing requires an explicit flag."""

import argparse
import json
import os
from pathlib import Path

import psycopg

from backend.retrieval.corpus import RetrievalError, load_corpus
from backend.retrieval.database import cached_embedding, connect_database, import_corpus, initialize_database, missing_embeddings
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.indexing import index_missing


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=Path, default=Path("data/processed/consumer_protection_2019.pages.jsonl"))
    parser.add_argument("--sections", type=Path, default=Path("data/processed/consumer_protection_2019.sections.jsonl"))
    parser.add_argument("--chunks", type=Path, default=Path("data/processed/consumer_protection_2019.chunks.jsonl"))
    parser.add_argument("--expected-pages", type=int, default=40)
    parser.add_argument("--expected-sections", type=int, default=107)
    parser.add_argument("--model", default=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
    parser.add_argument("--max-input-tokens", type=int, default=50_000, help="Per-run live indexing token ceiling")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--import-only", action="store_true", help="Import validated text; no API calls")
    actions.add_argument("--check-cache", action="store_true", help="Estimate pending inputs in an initialized database")
    actions.add_argument("--live", action="store_true", help="Make paid embedding calls; explicit opt-in")
    args = parser.parse_args()
    try:
        spec = EmbeddingSpec(model=args.model)
        if args.max_input_tokens < 1:
            raise RetrievalError("The live indexing token ceiling must be positive.")
        corpus = load_corpus(args.pages, args.sections, args.chunks,
                             expected_pages=args.expected_pages, expected_sections=args.expected_sections)
        counts = token_counts([chunk.text for chunk in corpus.chunks], spec)
        report = {"corpus_id": corpus.corpus_id, "chunks": len(counts), "input_tokens": sum(counts),
                  "max_chunk_tokens": max(counts), "model": spec.model, "dimensions": spec.dimensions,
                  "paid_api_calls": False}
        if spec.model == "text-embedding-3-small":
            report["estimated_full_index_usd"] = round(sum(counts) * 0.02 / 1_000_000, 10)
            report["price_note"] = "Illustrative standard input rate $0.02/1M, checked 2026-12-02; excludes retries/tax"
        if args.import_only or args.live or args.check_cache:
            with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
                initialize_database(connection)
                if args.import_only or args.live:
                    import_corpus(connection, corpus)
                pending = missing_embeddings(connection, corpus.corpus_id, spec)
                if args.check_cache:
                    present = connection.execute("SELECT count(*) FROM chunks WHERE corpus_id=%s", (corpus.corpus_id,)).fetchone()[0]
                    if present != len(corpus.chunks):
                        raise RetrievalError("Import the complete validated corpus before checking its embedding cache.")
                required_texts = {text for _, text in pending if cached_embedding(connection, text, spec) is None}
                report["pending_chunks"] = len(pending)
                report["uncached_unique_inputs"] = len(required_texts)
                report["pending_tokens"] = sum(token_counts(sorted(required_texts), spec))
                if args.live:
                    if report["pending_tokens"] > args.max_input_tokens:
                        raise RetrievalError("Pending inputs exceed the live indexing token ceiling; review the dry-run estimate.")
                    print(json.dumps({"preflight": report}, indent=2), flush=True)
                    report["new_embedding_requests"] = index_missing(connection, corpus.corpus_id, spec,
                                                                      OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", "")))
                    report["paid_api_calls"] = report["new_embedding_requests"] > 0
        print(json.dumps(report, indent=2))
    except RetrievalError as exc:
        parser.exit(1, f"Indexing failed: {exc}\n")
    except psycopg.Error:
        parser.exit(1, "Database operation failed; check connection, initialization and permissions. Credentials are not printed.\n")


if __name__ == "__main__":
    main()
