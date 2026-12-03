"""Preflight or explicitly import/index only the reviewed Consumer supporting sources."""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path

import psycopg

from backend.ingestion.consumer_updates import load_consumer_updates
from backend.retrieval.corpus import RetrievalError
from backend.retrieval.database import connect_database, import_corpus, initialize_database, missing_embeddings
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.indexing import index_missing


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--import-only", action="store_true")
    actions.add_argument("--live", action="store_true")
    parser.add_argument("--max-input-tokens", type=int, default=20_000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise RetrievalError("Choose a new output file in an existing directory.")
        if args.max_input_tokens < 1:
            raise RetrievalError("The token ceiling must be positive.")
        corpora = load_consumer_updates()
        spec = EmbeddingSpec()
        rows = [{"corpus_id": c.corpus_id, "document_id": c.sections[0].source.document_id,
                 "units": len(c.chunks), "input_tokens": sum(token_counts([x.text for x in c.chunks], spec))}
                for c in corpora]
        total = sum(r["input_tokens"] for r in rows)
        if total > args.max_input_tokens:
            raise RetrievalError("Reviewed updates exceed the per-run token ceiling.")
        requests = 0
        if args.live or args.import_only:
            with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
                initialize_database(connection)
                for corpus, row in zip(corpora, rows):
                    import_corpus(connection, corpus)
                    if args.live:
                        row["new_embedding_requests"] = index_missing(connection, corpus.corpus_id, spec,
                            OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", "")))
                        requests += row["new_embedding_requests"]
                    row["pending_units"] = len(missing_embeddings(connection, corpus.corpus_id, spec))
        report = {"recorded_at_utc": datetime.now(timezone.utc).isoformat(), "documents": rows,
                  "total_units": sum(r["units"] for r in rows), "input_tokens_full_collection": total,
                  "new_embedding_requests": requests, "paid_api_calls": requests > 0,
                  "model": asdict(spec), "original_act_reembedded": False,
                  "scope": "Reviewed supporting excerpts only; no complete current-law certification."}
        if args.output:
            with args.output.open("x", encoding="utf-8") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        print(json.dumps(report, indent=2))
    except psycopg.Error:
        parser.exit(1, "Consumer update database operation failed; credentials are not printed.\n")
    except (RetrievalError, ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"Consumer update indexing failed: {exc}\n")


if __name__ == "__main__":
    main()
