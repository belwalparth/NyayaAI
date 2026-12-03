"""Read a question from stdin and print evidence, never a generated legal answer."""

import argparse
from dataclasses import asdict
import json
import os
import sys

import psycopg

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder
from backend.retrieval.search import require_ready, search_exact
from backend.retrieval.hybrid import explicit_sections, search_hybrid


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-id", required=True, action="append", help="Repeat to search multiple approved snapshots")
    parser.add_argument("--model", default=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--retrieval", choices=["vector", "hybrid"], default="vector")
    args = parser.parse_args()
    try:
        if not 1 <= args.top_k <= 20:
            raise RetrievalError("top_k must be between 1 and 20.")
        spec = EmbeddingSpec(model=args.model)
        # Standard input avoids embedding private questions in shell history/args.
        if sys.stdin.isatty():
            print("Question (explicit hybrid section lookup stays local; semantic queries are sent to OpenAI for embedding):",
                  file=sys.stderr)
        question = sys.stdin.readline(100_001).strip()
        if len(question) > 100_000:
            raise RetrievalError("Question is too long.")
        with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
            register_types(connection)
            if args.retrieval == "hybrid" and explicit_sections(question):
                result = search_hybrid(connection, args.corpus_id, spec, question, top_k=args.top_k)
            else:
                require_ready(connection, args.corpus_id, spec)  # Fail before spending on a query.
                vector = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", "")).embed([question], spec)[0]
                result = (search_hybrid(connection, args.corpus_id, spec, question, vector, top_k=args.top_k)
                          if args.retrieval == "hybrid" else search_exact(connection, args.corpus_id, spec, vector, top_k=args.top_k))
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    except RetrievalError as exc:
        parser.exit(1, f"Search failed: {exc}\n")
    except psycopg.Error:
        parser.exit(1, "Database operation failed; check connectivity, schema and corpus readiness.\n")


if __name__ == "__main__":
    main()
