"""Focused retrieval smoke checks; offline preflight unless --live is explicit.

Uses public synthetic questions only. No answer generation or current-law claim.
"""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path

import psycopg

from backend.ingestion.awareness import MANIFEST, load_awareness_corpora
from backend.retrieval.corpus import RetrievalError
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.search import require_ready, search_exact


RIGHTS_MANIFEST = Path("data/raw/awareness/rights_police.manifest.json")
QUESTIONS = Path("data/processed/rights_police.questions.jsonl")


def load_cases(corpora) -> list[dict]:
    cases = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines()]
    identities = {(p.source.document_id, p.provision_label) for c in corpora for p in c.sections}
    if not cases or len({c["id"] for c in cases}) != len(cases):
        raise RetrievalError("Retrieval cases need unique IDs.")
    for case in cases:
        if not case["question"].strip() or not case["expected"]:
            raise RetrievalError("Retrieval cases need a question and expected evidence.")
        if not {tuple(x) for x in case["expected"]} <= identities:
            raise RetrievalError("Expected retrieval evidence is missing from the pinned corpus.")
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise RetrievalError("Choose a new report file in an existing directory.")
        corpora = (*load_awareness_corpora(), *load_awareness_corpora(RIGHTS_MANIFEST))
        cases = load_cases(corpora)
        spec = EmbeddingSpec()
        report = {"recorded_at_utc": datetime.now(timezone.utc).isoformat(),
            "cases": len(cases), "search_corpora": len(corpora),
            "search_chunks": sum(len(c.chunks) for c in corpora), "model": asdict(spec),
            "query_input_tokens": sum(token_counts([c["question"] for c in cases], spec)),
            "query_embedding_requests": 0, "generation_requests": 0, "paid_api_calls": False,
            "notes": ["Exploratory top-five retrieval, not legal accuracy or an answer-quality benchmark.",
                      "Pass means at least one expected provision occurs in the top five.",
                      "All-question searches include the original awareness batch and this expansion.",
                      "Version, transition, exceptions and public answer activation remain separate reviews."]}
        if args.live:
            canonical = {chunk.chunk_id: json.loads(json.dumps(asdict(chunk)))
                         for c in corpora for chunk in c.chunks}
            rows = []
            with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
                register_types(connection)
                ids = [c.corpus_id for c in corpora]
                require_ready(connection, ids, spec)
                embedder = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", ""))
                for case in cases:
                    vector = embedder.embed([case["question"]], spec)[0]
                    report["query_embedding_requests"] += 1
                    result = search_exact(connection, ids, spec, vector, top_k=5)
                    matches = []
                    for match in result.matches:
                        if canonical.get(match.chunk["chunk_id"]) != match.chunk:
                            raise RetrievalError("Retrieved chunk differs from its pinned source record.")
                        matches.append({"document_id": match.chunk["source"]["document_id"],
                            "provision_label": match.chunk["provision_label"], "similarity": match.similarity})
                    got = {(m["document_id"], m["provision_label"]) for m in matches}
                    expected = {tuple(x) for x in case["expected"]}
                    row = {"id": case["id"], "question": case["question"],
                        "expected": case["expected"], "matches": matches,
                        "expected_hit_at_5": bool(got & expected),
                        "all_expected_found_at_5": expected <= got, "source_records_verified": True}
                    rows.append(row)
                    print(json.dumps({"case": row["id"], "hit": row["expected_hit_at_5"]}), flush=True)
            report.update(results=rows, paid_api_calls=True,
                          expected_hits_at_5=sum(r["expected_hit_at_5"] for r in rows))
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        print(json.dumps(report, indent=2))
    except psycopg.Error:
        parser.exit(1, "Rights retrieval database check failed; credentials are not printed.\n")
    except (RetrievalError, OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Rights retrieval check failed: {exc}\n")


if __name__ == "__main__":
    main()
