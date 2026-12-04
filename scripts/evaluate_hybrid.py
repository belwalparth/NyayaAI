"""Zero-API comparison: saved vector top-k versus local keyword and RRF rankings."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import uuid

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from backend.generation.answers import GenerationError
from backend.generation.replay import load_evaluation_replays
from backend.retrieval.corpus import RetrievalError, load_corpus
from backend.retrieval.database import connect_database, initialize_database, import_corpus
from backend.retrieval.evaluation import score_case, summarize_rankings
from backend.retrieval.hybrid import RRF_K, fuse_rankings, lookup_sections, search_keywords


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    base = "data/processed/consumer_protection_2019"
    parser.add_argument("--questions", type=Path, default=Path(base + ".questions-expanded.jsonl"))
    parser.add_argument("--report", type=Path, default=Path("data/reports/consumer_protection_2019.retrieval-expanded.json"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--allow-provisional", action="store_true")
    parser.add_argument("--run", action="store_true", help="Enable local PostgreSQL queries; never calls an embedding/model API")
    args = parser.parse_args()
    try:
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise RetrievalError("Output must be a new file in an existing directory.")
        corpus = load_corpus(Path(base + ".pages.jsonl"), Path(base + ".sections.jsonl"), Path(base + ".chunks.jsonl"))
        questions, top_k, replays = load_evaluation_replays(args.questions, args.report, corpus)
        if not args.run:
            print(json.dumps({"questions": len(questions), "top_k": top_k,
                              "preflight_passed": True, "paid_api_calls": False, "database_queries": False}))
            return
        if any(q["label_status"] == "provisional" for q in questions) and not args.allow_provisional:
            raise RetrievalError("Use --allow-provisional to acknowledge the unreviewed labels.")
        url = os.environ.get("DATABASE_URL", "")
        if not url or conninfo_to_dict(url).get("host") not in {"db", "localhost", "127.0.0.1"}:
            raise RetrievalError("This disposable evaluation requires an explicit local PostgreSQL URL.")
        schema = "m3_eval_" + uuid.uuid4().hex
        rows = {name: [] for name in ("vector_saved", "keyword", "hybrid_rrf")}
        probes = []
        with connect_database(url, schema=schema) as connection:
            try:
                initialize_database(connection, schema=schema)
                import_corpus(connection, corpus)  # No embeddings are imported or requested.
                for question, vector in zip(questions, replays):
                    keywords = search_keywords(connection, [corpus.corpus_id], question["question"], top_k=top_k)
                    hybrid = fuse_rankings(vector, keywords, top_k=top_k)
                    keyword_parents = {h.parent["section_id"]: h.parent for h in keywords}
                    rows["vector_saved"].append(score_case(question, [m.chunk for m in vector.matches], vector.parent_sections))
                    rows["keyword"].append(score_case(question, [h.chunk for h in keywords], tuple(keyword_parents.values())))
                    fused = score_case(question, [m.chunk for m in hybrid.matches], hybrid.parent_sections)
                    fused["matches"] = [{"chunk_id": m.chunk["chunk_id"], "section_number": m.chunk["section_number"],
                                         "vector_rank": m.vector_rank, "keyword_rank": m.keyword_rank,
                                         "rrf_score": m.rrf_score} for m in hybrid.matches]
                    rows["hybrid_rrf"].append(fused)
                for query, expected in (("Show section 35", {35}), ("Explain section 69(2)", {69}),
                                        ("Compare sections 84 and 87", {84, 87}), ("Show section 9999", set())):
                    result = lookup_sections(connection, [corpus.corpus_id], query)
                    found = {m.chunk["section_number"] for m in result.matches}
                    probes.append({"question": query, "found_sections": sorted(found),
                                   "expected_sections": sorted(expected), "passed": found == expected,
                                   "missing_sections": result.missing_sections,
                                   "full_parent_text_preserved": all(p["text"] == next(s.text for s in corpus.sections
                                        if s.section_id == p["section_id"]) for p in result.parent_sections)})
            finally:
                # Only this script-generated UUID schema is removed, never nyaya/public.
                connection.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        report = {"recorded_at_utc": datetime.now(timezone.utc).isoformat(), "corpus_id": corpus.corpus_id,
                  "vector_report_sha256": sha256(args.report.read_bytes()).hexdigest(),
                  "questions_sha256": sha256(args.questions.read_bytes()).hexdigest(),
                  "top_k": top_k, "candidate_depth_per_ranker": top_k, "rrf_k": RRF_K,
                  "paid_api_calls": False, "query_embedding_requests": 0, "generation_requests": 0,
                  "labels_provisional": any(q["label_status"] == "provisional" for q in questions),
                  "not_legal_validation": True, "summaries": {name: summarize_rankings(result) for name, result in rows.items()},
                  "by_category": {name: {c: summarize_rankings([r for r in result if r["category"] == c])
                                        for c in sorted({r["category"] for r in result})} for name, result in rows.items()},
                  "direct_section_probes": probes, "results": rows,
                  "scope_note": "Saved vector top-k only, local PostgreSQL keyword top-k and equal-weight RRF. No deeper vector candidates, fresh semantic evaluation or legal validation. Eight unsupported requests are unscored retrieval probes, not abstention successes. Explicit section probes are separate from the original 32 questions."}
        if args.output:
            with args.output.open("x", encoding="utf-8") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        print(json.dumps({k: v for k, v in report.items() if k not in {"results", "by_category"}}, indent=2))
    except psycopg.Error as exc:
        parser.exit(1, f"Local PostgreSQL evaluation failed (SQLSTATE {exc.sqlstate}); credentials are not printed.\n")
    except (RetrievalError, GenerationError, OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Hybrid evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
