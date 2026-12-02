"""Ollama answer CLI. Default is preflight; --live enables generation and fresh query embeddings."""

import argparse
import json
import os
from pathlib import Path
import sys

import psycopg

from backend.generation.answers import GenerationError, make_evidence
from backend.generation.ollama import DEFAULT_OLLAMA_MODEL, OllamaGenerator, OllamaSettings, prepare_request
from backend.generation.replay import load_replay
from backend.retrieval.corpus import RetrievalError, load_corpus
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.search import require_ready, search_exact


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay-report", type=Path, help="Use saved benchmark rankings; no embedding/DB requests")
    mode.add_argument("--corpus-id", action="append", help="Fresh retrieval; repeat to select multiple snapshots")
    parser.add_argument("--question-id", help="Required with --replay-report")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL))
    parser.add_argument("--ollama-url", default=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"))
    parser.add_argument("--num-ctx", type=int, default=os.environ.get("OLLAMA_NUM_CTX", "8192"))
    parser.add_argument("--max-output-tokens", type=int, default=900)
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    try:
        if not 1 <= args.top_k <= 20:
            raise GenerationError("top_k must be between 1 and 20.")
        if bool(args.replay_report) != bool(args.question_id):
            raise GenerationError("Use --question-id exactly when replaying a benchmark report.")
        settings = OllamaSettings(args.ollama_url, args.model, args.num_ctx, args.max_output_tokens, args.timeout)
        if args.replay_report:
            base = Path("data/processed/consumer_protection_2019")
            corpus = load_corpus(Path(str(base) + ".pages.jsonl"), Path(str(base) + ".sections.jsonl"),
                                 Path(str(base) + ".chunks.jsonl"))
            question, result = load_replay(args.replay_report, args.question_id, corpus, top_k=args.top_k)
        else:
            # Keep private questions out of command arguments and persisted reports.
            if sys.stdin.isatty():
                print("Question (fresh live retrieval sends it to OpenAI for embedding):", file=sys.stderr)
            question = sys.stdin.readline(100_001).strip()
            if len(question) > 100_000:
                raise GenerationError("Question is too long.")
            spec = EmbeddingSpec(model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
            tokens = token_counts([question], spec)[0]
            if not args.live:
                print(json.dumps({"generation_run": False, "paid_api_calls": False,
                                  "query_embedding_tokens": tokens, "provider": "ollama", "model": settings.model}))
                return
            with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
                register_types(connection)
                require_ready(connection, args.corpus_id, spec)
                vector = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", "")).embed([question], spec)[0]
                result = search_exact(connection, args.corpus_id, spec, vector, top_k=args.top_k)
        evidence = make_evidence(result)
        payload = prepare_request(question, evidence, settings)
        if not args.live:
            print(json.dumps({"generation_run": False, "paid_api_calls": False,
                              "provider": "ollama", "model": settings.model, "num_ctx": settings.num_ctx,
                              "parents": len(evidence), "top_k": args.top_k,
                              "message_utf8_bytes": len(json.dumps(payload["messages"], ensure_ascii=False).encode("utf-8"))}))
            return
        answer = OllamaGenerator(settings).generate(question, evidence)
        print(json.dumps({**answer, "corpus_ids": result.corpus_ids, "top_k": args.top_k,
                          "retrieval_mode": "replay" if args.replay_report else "fresh",
                          "retrieval_warnings": result.warnings}, ensure_ascii=False, indent=2))
    except (GenerationError, RetrievalError) as exc:
        parser.exit(1, f"Answer unavailable: {exc}\n")
    except psycopg.Error:
        parser.exit(1, "Answer unavailable: database operation failed; credentials are not printed.\n")


if __name__ == "__main__":
    main()
