"""Preflight by default; explicitly index pinned snapshots without enabling answers."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

import psycopg

from backend.ingestion.awareness import MANIFEST, load_awareness_corpora
from backend.retrieval.corpus import RetrievalError
from backend.retrieval.database import connect_database, import_corpus, initialize_database, missing_embeddings
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder
from backend.retrieval.indexing import index_missing
from scripts.prepare_awareness import preflight


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--live", action="store_true")
    actions.add_argument("--import-only", action="store_true")
    actions.add_argument("--check", action="store_true", help="Read existing database counts; no writes or API calls")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--max-input-tokens", type=int, default=100_000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise RetrievalError("Choose a new report file in an existing directory.")
        report = preflight(args.manifest)
        if args.max_input_tokens < 1 or report["input_tokens"] > args.max_input_tokens:
            raise RetrievalError("Snapshot inputs exceed the positive per-run token ceiling.")
        requests = 0
        if args.live or args.import_only or args.check:
            corpora = load_awareness_corpora(args.manifest, for_indexing=not args.check)
            spec = EmbeddingSpec()
            # Construct credentials before the first database write.
            embedder = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", "")) if args.live else None
            with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
                if not args.check:
                    initialize_database(connection)
                for corpus, row in zip(corpora, report["documents"]):
                    if not args.check:
                        import_corpus(connection, corpus)
                    if embedder is not None:
                        row["new_embedding_requests"] = index_missing(connection, corpus.corpus_id, spec, embedder)
                        requests += row["new_embedding_requests"]
                    row["stored_chunks"] = connection.execute(
                        "SELECT count(*) FROM chunks WHERE corpus_id=%s", (corpus.corpus_id,)).fetchone()[0]
                    row["pending_embeddings"] = len(missing_embeddings(connection, corpus.corpus_id, spec))
                    # Count from the database, not the number of attempted requests.
                    row["stored_embeddings"] = connection.execute("""
                        SELECT count(*) FROM embeddings e JOIN chunks c USING(chunk_id)
                        WHERE c.corpus_id=%s AND e.provider=%s AND e.model=%s AND e.dimensions=%s
                        AND e.text_sha256=c.text_sha256
                        """, (corpus.corpus_id, spec.provider, spec.model, spec.dimensions)).fetchone()[0]
                    print(json.dumps({"progress": row["document_id"],
                        "stored_embeddings": row["stored_embeddings"],
                        "pending_embeddings": row["pending_embeddings"]}), flush=True)
            report["database_imported"] = all(d["stored_chunks"] == d["units"] for d in report["documents"])
            report["embedding_complete"] = report["database_imported"] and all(
                d["stored_embeddings"] == d["units"] and d["pending_embeddings"] == 0 for d in report["documents"])
        report.update(new_embedding_requests=requests, paid_api_calls=requests > 0,
                      recorded_at_utc=datetime.now(timezone.utc).isoformat())
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        print(json.dumps(report, indent=2))
    except psycopg.Error:
        parser.exit(1, "Awareness database operation failed; check connectivity/permissions. Credentials are not printed.\n")
    except (RetrievalError, OSError) as exc:
        parser.exit(1, f"Awareness indexing failed: {exc}\n")


if __name__ == "__main__":
    main()
