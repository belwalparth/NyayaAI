"""Preflight saved everyday sources; explicitly index missing vectors into local pgvector."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

import psycopg

from backend.ingestion.everyday import TOPICS, load_everyday_corpora
from backend.retrieval.collections import local_preview_enabled
from backend.retrieval.corpus import RetrievalError
from backend.retrieval.database import connect_database, import_corpus, missing_embeddings, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.indexing import index_missing


def preflight() -> tuple[tuple, dict]:
    corpora = load_everyday_corpora()
    ids = [c.sections[0].source.document_id for c in corpora]
    if len(ids) != len(set(ids)) or set(ids) != set(TOPICS):
        raise RetrievalError("Everyday source identities differ from the registered batch.")
    spec = EmbeddingSpec()
    rows = []
    for c in corpora:
        source = c.sections[0].source
        counts = token_counts([chunk.text for chunk in c.chunks], spec)
        rows.append({"document_id": source.document_id, "corpus_id": c.corpus_id,
                     "sha256": source.sha256, "source_url": source.source_url,
                     "units": len(counts), "input_tokens": sum(counts),
                     "max_chunk_tokens": max(counts), "topics": list(TOPICS[source.document_id])})
    return corpora, {"recorded_at_utc": datetime.now(timezone.utc).isoformat(),
                     "documents": rows, "total_documents": len(rows),
                     "total_units": sum(r["units"] for r in rows),
                     "input_tokens": sum(r["input_tokens"] for r in rows),
                     "new_embedding_requests": 0, "database_imported": False,
                     "embedding_complete": False, "public_activation": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--max-input-tokens", type=int, default=80_000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise RetrievalError("Choose a new report path in an existing directory.")
        corpora, report = preflight()
        if not 0 < report["input_tokens"] <= args.max_input_tokens:
            raise RetrievalError("Everyday input exceeds the positive per-run token ceiling.")
        spec = EmbeddingSpec()
        if args.live or args.check:
            if not local_preview_enabled():
                raise RetrievalError("Everyday indexing is restricted to the opted-in local database.")
            embedder = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", "")) if args.live else None
            try:
                with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
                    register_types(connection)
                    for corpus, row in zip(corpora, report["documents"]):
                        if args.live:
                            import_corpus(connection, corpus)
                            row["new_embedding_requests"] = index_missing(connection, corpus.corpus_id, spec, embedder)
                            report["new_embedding_requests"] += row["new_embedding_requests"]
                        row["stored_chunks"] = connection.execute(
                            "SELECT count(*) FROM chunks WHERE corpus_id=%s", (corpus.corpus_id,)).fetchone()[0]
                        row["pending_embeddings"] = len(missing_embeddings(connection, corpus.corpus_id, spec))
                        row["stored_embeddings"] = connection.execute("""
                            SELECT count(*) FROM embeddings e JOIN chunks c USING(chunk_id)
                            WHERE c.corpus_id=%s AND e.provider=%s AND e.model=%s AND e.dimensions=%s
                            AND e.text_sha256=c.text_sha256
                            """, (corpus.corpus_id, spec.provider, spec.model, spec.dimensions)).fetchone()[0]
                        print(json.dumps({"progress": row["document_id"], "stored": row["stored_embeddings"],
                                          "pending": row["pending_embeddings"]}), flush=True)
                report["database_imported"] = all(r["stored_chunks"] == r["units"] for r in report["documents"])
                report["embedding_complete"] = report["database_imported"] and all(
                    r["stored_embeddings"] == r["units"] and r["pending_embeddings"] == 0 for r in report["documents"])
            finally:
                if embedder:
                    embedder.client.close()
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        print(json.dumps(report, indent=2))
    except psycopg.Error:
        parser.exit(1, "Local everyday database operation failed; credentials are not printed.\n")
    except (RetrievalError, OSError) as exc:
        parser.exit(1, f"Everyday indexing failed: {exc}\n")


if __name__ == "__main__":
    main()
