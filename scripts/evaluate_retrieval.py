"""Live evaluation of curated questions only; never a substitute for legal validation."""

import argparse
import json
import os
from pathlib import Path

import psycopg

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.evaluation import load_questions, score_ranking
from backend.retrieval.search import require_ready, search_exact


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path,
                        default=Path("data/processed/consumer_protection_2019.questions.jsonl"))
    parser.add_argument("--corpus-id", required=True, action="append")
    parser.add_argument("--model", default=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--allow-provisional", action="store_true")
    parser.add_argument("--live", action="store_true", help="Explicit opt-in to paid query embeddings")
    args = parser.parse_args()
    try:
        if not 1 <= args.top_k <= 20:
            raise RetrievalError("top_k must be between 1 and 20.")
        questions = load_questions(args.questions)
        spec = EmbeddingSpec(model=args.model)
        counts = token_counts([question["question"] for question in questions], spec)
        if not args.live:
            print(json.dumps({"questions": len(questions), "input_tokens": sum(counts),
                              "paid_api_calls": False, "evaluation_run": False}, indent=2))
            return
        if any(question["label_status"] == "provisional" for question in questions) and not args.allow_provisional:
            raise RetrievalError("Review provisional labels or explicitly pass --allow-provisional.")
        results = []
        with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
            register_types(connection)
            require_ready(connection, args.corpus_id, spec)
            embedder = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", ""))
            for question in questions:
                vector = embedder.embed([question["question"]], spec)[0]
                result = search_exact(connection, args.corpus_id, spec, vector, top_k=args.top_k)
                ranked = [(match.chunk["source"]["document_id"], match.chunk["section_number"])
                          for match in result.matches]
                expected = {(target["document_id"], target["section_number"])
                            for target in question["expected_evidence"]}
                results.append({"id": question["id"], **score_ranking(expected, ranked)})
        print(json.dumps({"model": spec.model, "corpus_ids": args.corpus_id, "top_k": args.top_k,
                          "labels_provisional": any(q["label_status"] == "provisional" for q in questions),
                          "mean_recall_at_k": sum(row["recall_at_k"] for row in results) / len(results),
                          "mrr_at_k": sum(row["reciprocal_rank_at_k"] for row in results) / len(results),
                          "results": results, "not_legal_validation": True}, indent=2))
    except RetrievalError as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")
    except psycopg.Error:
        parser.exit(1, "Database operation failed during evaluation; credentials are not printed.\n")


if __name__ == "__main__":
    main()
