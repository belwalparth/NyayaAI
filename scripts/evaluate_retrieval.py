"""Live evaluation of curated questions only; never a substitute for legal validation."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import time

import psycopg

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.evaluation import load_questions, score_ranking, summarize_results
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
    parser.add_argument("--output", type=Path, help="Save curated benchmark rankings as JSON; refuses to overwrite")
    args = parser.parse_args()
    try:
        if not 1 <= args.top_k <= 20:
            raise RetrievalError("top_k must be between 1 and 20.")
        questions = load_questions(args.questions)
        questions_sha256 = sha256(args.questions.read_bytes()).hexdigest()
        spec = EmbeddingSpec(model=args.model)
        counts = token_counts([question["question"] for question in questions], spec)
        if not args.live:
            print(json.dumps({"questions": len(questions), "input_tokens": sum(counts),
                              "unsupported_questions": sum(q.get("expected_behavior") == "abstain" for q in questions),
                              "questions_sha256": questions_sha256,
                              "paid_api_calls": False, "evaluation_run": False}, indent=2))
            return
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise RetrievalError("Output must be a new file in an existing directory.")
        if any(question["label_status"] == "provisional" for question in questions) and not args.allow_provisional:
            raise RetrievalError("Review provisional labels or explicitly pass --allow-provisional.")
        results = []
        started = time.perf_counter()
        with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
            register_types(connection)
            require_ready(connection, args.corpus_id, spec)
            # Reject stale/mis-scoped targets before sending any paid query.
            available = set(connection.execute("""
                SELECT record->'source'->>'document_id', section_number FROM sections
                WHERE corpus_id=ANY(%s)
            """, (args.corpus_id,)).fetchall())
            for question in questions:
                if any((target["document_id"], target["section_number"]) not in available
                       for target in question["expected_evidence"]):
                    raise RetrievalError("An evaluation target is absent from the selected snapshots.")
            embedder = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", ""))
            for question in questions:
                vector = embedder.embed([question["question"]], spec)[0]
                result = search_exact(connection, args.corpus_id, spec, vector, top_k=args.top_k)
                ranked = [(match.chunk["source"]["document_id"], match.chunk["section_number"])
                          for match in result.matches]
                expected = {(target["document_id"], target["section_number"])
                            for target in question["expected_evidence"]}
                behavior = question.get("expected_behavior", "retrieve")
                metrics = score_ranking(expected, ranked) if behavior == "retrieve" else {
                    "recall_at_k": None, "reciprocal_rank_at_k": None}
                results.append({"id": question["id"], "question": question["question"],
                                "category": question.get("category", "baseline"),
                                "expected_behavior": behavior, "expected_evidence": question["expected_evidence"],
                                "reason": question.get("reason"), **metrics,
                                "abstention_evaluated": False,
                                "parent_count": len(result.parent_sections),
                                "matches": [{"rank": rank, "chunk_id": match.chunk["chunk_id"],
                                             "document_id": match.chunk["source"]["document_id"],
                                             "section_number": match.chunk["section_number"],
                                             "similarity": match.similarity,
                                             "text_preview": match.chunk["text"][:240]}
                                            for rank, match in enumerate(result.matches, 1)]})
        report = {"model": spec.model, "dimensions": spec.dimensions,
                          "corpus_ids": args.corpus_id, "top_k": args.top_k,
                          "questions_sha256": questions_sha256,
                          "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
                          "elapsed_seconds": time.perf_counter() - started,
                          "query_embedding_requests": len(results), "input_tokens_preflight": sum(counts),
                          "labels_provisional": any(q["label_status"] == "provisional" for q in questions),
                          **summarize_results(results),
                          "by_category": {category: summarize_results([r for r in results if r["category"] == category])
                                          for category in sorted({r["category"] for r in results})},
                          "abstention_note": "Retrieval only; unsupported cases are inspection probes, not abstention tests.",
                          "results": results, "not_legal_validation": True}
        rendered = json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(rendered + "\n")
        print(rendered)
    except RetrievalError as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")
    except psycopg.Error:
        parser.exit(1, "Database operation failed during evaluation; credentials are not printed.\n")
    except OSError:
        parser.exit(1, "Evaluation file operation failed; check question/output paths and permissions.\n")


if __name__ == "__main__":
    main()
