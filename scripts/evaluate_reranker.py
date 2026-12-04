"""Compare saved vector candidates with optional local CPU cross-encoder reranking."""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
from statistics import mean, median
from time import perf_counter
from importlib.metadata import version

from backend.generation.answers import GenerationError
from backend.generation.replay import load_evaluation_replays
from backend.retrieval.corpus import RetrievalError, load_corpus
from backend.retrieval.evaluation import score_case, summarize_rankings
from backend.retrieval.reranking import LocalReranker, MODEL, REVISION, MAX_LENGTH, STRIDE, rerank


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    base = "data/processed/consumer_protection_2019"
    parser.add_argument("--questions", type=Path, default=Path(base + ".questions-expanded.jsonl"))
    parser.add_argument("--report", type=Path, default=Path("data/reports/consumer_protection_2019.retrieval-expanded.json"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--allow-provisional", action="store_true")
    parser.add_argument("--download-model", action="store_true", help="Allow public pinned model download; no queries sent")
    args = parser.parse_args()
    try:
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise RetrievalError("Output must be a new file in an existing directory.")
        corpus = load_corpus(Path(base + ".pages.jsonl"), Path(base + ".sections.jsonl"), Path(base + ".chunks.jsonl"))
        questions, top_k, replays = load_evaluation_replays(args.questions, args.report, corpus)
        if not args.run:
            print(json.dumps({"preflight_passed": True, "questions": len(questions), "top_k": top_k,
                              "paid_api_calls": False, "model_loaded": False}))
            return
        if not args.output:
            raise RetrievalError("A new --output file is required for the measured run.")
        if any(q["label_status"] == "provisional" for q in questions) and not args.allow_provisional:
            raise RetrievalError("Use --allow-provisional to acknowledge the unreviewed labels.")
        started = perf_counter()
        scorer = LocalReranker(Path(".cache/reranker"), allow_download=args.download_model)
        load_seconds = perf_counter() - started
        # Separate warm-up cost from per-question timings. Does not use benchmark labels.
        started = perf_counter()
        scorer.score("What is a consumer?", "A consumer buys goods or hires services.")
        warmup_seconds = perf_counter() - started
        rows = {"vector_saved": [], "vector_reranked": []}
        for question, vector in zip(questions, replays):
            result = rerank(question["question"], vector, scorer)
            rows["vector_saved"].append(score_case(question, [m.chunk for m in vector.matches], vector.parent_sections))
            row = score_case(question, [m.chunk for m in result.matches], result.parent_sections)
            row.update(elapsed_seconds=result.elapsed_seconds,
                       matches=[{k: v for k, v in asdict(m).items() if k != "chunk"} |
                                {"chunk_id": m.chunk["chunk_id"], "section_number": m.chunk["section_number"]}
                                for m in result.matches], warnings=result.warnings)
            rows["vector_reranked"].append(row)
            print(json.dumps({"completed": len(rows["vector_reranked"]), "id": question["id"]}), flush=True)
        times = [r["elapsed_seconds"] for r in rows["vector_reranked"]]
        report = {"recorded_at_utc": datetime.now(timezone.utc).isoformat(), "corpus_id": corpus.corpus_id,
                  "questions_sha256": sha256(args.questions.read_bytes()).hexdigest(),
                  "vector_report_sha256": sha256(args.report.read_bytes()).hexdigest(),
                  "model": MODEL, "revision": REVISION, "device": "cpu", "torch_threads": 2,
                  "versions": {p: version(p) for p in ("torch", "transformers", "tokenizers")},
                  "platform": platform.platform(), "processor": platform.processor(),
                  "candidate_depth": top_k, "top_k": top_k, "max_length": MAX_LENGTH, "stride": STRIDE,
                  "aggregation": "maximum raw window logit; ties retain vector rank",
                  "model_load_seconds_including_download_if_enabled": load_seconds, "warmup_seconds": warmup_seconds,
                  "reranking_latency_seconds": {"mean": mean(times), "median": median(times), "max": max(times)},
                  "paid_api_calls": False, "query_embedding_requests": 0, "generation_requests": 0,
                  "labels_provisional": any(q["label_status"] == "provisional" for q in questions),
                  "not_legal_validation": True, "summaries": {k: summarize_rankings(v) for k, v in rows.items()},
                  "results": rows,
                  "scope_note": "Reorders the same saved top-five chunks; cannot improve recall@5 or recover missing candidates. All token windows scored; original full parents retained. Eight unsupported probes have no retrieval score or abstention measurement. Development-set experiment, no held-out legal validation or generation rerun."}
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))
    except (RetrievalError, GenerationError, OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Reranker evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
