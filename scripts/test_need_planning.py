"""Explicit local test of automatic plans, per-need retrieval and grouped answers."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter

from backend.generation.answers import GenerationError
from backend.generation.openai_provider import OpenAIGenerator, OpenAISettings
from backend.query_planning import PLAN_PROMPT, grouped_input, request_plan, resolve_grouped, scope_need
from backend.retrieval.collections import local_preview_enabled, reviewed_collections
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.search import require_ready, search_exact
from scripts.compare_retrieval_strategies import FIXTURES, REPORT as BASELINE, key


REPORT = Path("data/reports/need_planning.trial.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true")
    parser.add_argument("--resume", action="store_true", help="Skip all previously attempted cases; no automatic retries")
    parser.add_argument("--case-limit", type=int, default=10)
    parser.add_argument("--report", default=str(REPORT), help="New file within data/reports; existing attempts require --resume")
    args = parser.parse_args()
    report_path = Path(args.report)
    if report_path.resolve().parent != Path("data/reports").resolve():
        parser.error("Report must stay in data/reports")
    if not local_preview_enabled() or not 1 <= args.case_limit <= 10:
        parser.error("Requires local preview and one to ten synthetic cases")
    digest = sha256(FIXTURES.read_bytes()).hexdigest()
    cases = json.loads(FIXTURES.read_text(encoding="utf-8"))["cases"][:args.case_limit]
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    collections = reviewed_collections()
    corpora = {c.corpus_id: c for g in collections for c in g.corpora}
    available = {p.section_id: asdict(p) for c in corpora.values() for p in c.sections}
    spec = EmbeddingSpec(model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
    if baseline["fixtures_sha256"] != digest or baseline["corpus_ids"] != list(corpora) or baseline["embedding_model"] != spec.model:
        raise ValueError("Baseline differs from current fixtures, sources or model")
    prompt_digest = sha256(PLAN_PROMPT.encode()).hexdigest()
    if report_path.exists():
        if not args.resume:
            parser.error("Report already exists; use --resume to skip attempted cases")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if (report["fixtures_sha256"] != digest or report["corpus_ids"] != list(corpora)
                or report.get("planner_prompt_sha256") != prompt_digest):
            raise ValueError("Saved trial has different fixture/source/prompt identities")
    else:
        report = {"fixtures_sha256": digest, "corpus_ids": list(corpora), "synthetic_cases_only": True,
                  "planner_prompt_sha256": prompt_digest, "planner_prompt": PLAN_PROMPT,
                  "planner_requests": 0, "query_embedding_requests": 0, "query_embedding_tokens": 0,
                  "answer_requests": 0, "source_embedding_requests": 0, "cases": [],
                  "limits": ["Planner/answer model behaviour is sampled once per question, not statistically established.",
                             "Exact quote anchors do not prove semantic faithfulness or completeness of a plan.",
                             "Evidence targets are candidates, not legal accuracy or anonymity guarantees.",
                             "This changes planning, evidence allocation, expansion and output together; it does not isolate their effects.",
                             "Live chat, public contracts, source activation and database corpus are unchanged."]}
    def save():
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    generator = OpenAIGenerator(OpenAISettings(timeout_seconds=45), os.environ["OPENAI_API_KEY"])
    embedder = OpenAIEmbedder(os.environ["OPENAI_API_KEY"])
    attempted = {row["id"] for row in report["cases"]}
    try:
        with connect_database(os.environ["DATABASE_URL"]) as connection:
            register_types(connection)
            require_ready(connection, list(corpora), spec)
            for case in cases:
                if case["id"] in attempted:
                    continue
                row = {"id": case["id"], "phase": "plan", "baseline_target_groups": next(c for c in baseline["cases"] if c["id"] == case["id"])["modes"]["baseline"]["target_groups"]}
                report["cases"].append(row)
                report["planner_requests"] += 1
                save()
                try:
                    started = perf_counter()
                    def record_output(content, usage):
                        # Only fixed public synthetic cases reach this harness.
                        # Quarantine the draft; validation still gates all retrieval.
                        row["unvalidated_planner_output"] = content
                        row["planning_usage"] = usage
                        save()
                    plan, usage = request_plan(generator.client, generator.settings.model, case["question"], on_output=record_output)
                    row.update(plan=plan.model_dump(), planning_usage=usage, planning_seconds=round(perf_counter() - started, 3), phase="retrieval")
                    save()
                    results = []
                    row["needs"] = []
                    for i, need in enumerate(plan.needs):
                        slots = 5 // len(plan.needs) + (i < 5 % len(plan.needs))
                        report["query_embedding_requests"] += 1
                        report["query_embedding_tokens"] += token_counts([need.search_query], spec)[0]
                        save()
                        started = perf_counter()
                        vector = embedder.embed([need.search_query], spec)[0]
                        found = search_exact(connection, list(corpora), spec, vector, top_k=20)
                        selected = scope_need(found, collections, slots)
                        results.append(selected)
                        row["needs"].append({"id": f"N{i + 1}", "anchor_slots": slots,
                            "retrieval_seconds": round(perf_counter() - started, 3),
                            "evidence": [{"section_id": p["section_id"], "document": key(p)[0], "provision": key(p)[1]} for p in selected.parent_sections]})
                    present = {key(p) for result in results for p in result.parent_sections}
                    if any(json.dumps(p, sort_keys=True) != json.dumps(available.get(p["section_id"]), sort_keys=True) for result in results for p in result.parent_sections):
                        raise ValueError("Unexpected evidence record")
                    row["target_groups"] = {need: any(tuple(p) in present for p in choices) for need, choices in case["targets"].items()}
                    row["target_groups_by_need"] = {f"N{i+1}": {name: any(tuple(p) in {key(parent) for parent in result.parent_sections} for p in choices) for name, choices in case["targets"].items()} for i,result in enumerate(results)}
                    messages, schema, associations = grouped_input(case["question"], plan, results)
                    row["phase"] = "answer"
                    report["answer_requests"] += 1
                    save()
                    started = perf_counter()
                    response = generator.client.responses.create(model=generator.settings.model, store=False,
                        reasoning={"effort": "none"}, max_output_tokens=2048, input=messages,
                        text={"format": {"type": "json_schema", "name": "need_answers", "strict": True, "schema": schema}})
                    if response.status != "completed" or not response.output_text:
                        raise ValueError("No complete grouped answer")
                    row["answer_usage"] = response.usage.model_dump() if response.usage else {}
                    row["unvalidated_answer_output"] = response.output_text
                    save()  # Explicit public-synthetic audit, never rendered as a validated answer.
                    row["responses"] = resolve_grouped(response.output_text, associations)
                    row.update(answer_seconds=round(perf_counter() - started, 3), phase="complete")
                except Exception as exc:
                    row["error_type"] = type(exc).__name__
                    row["error_http_status"] = getattr(exc, "status_code", None)
                    if isinstance(exc, GenerationError):
                        row["error_detail"] = str(exc)
                    if hasattr(exc, "errors"):
                        row["validation_errors"] = exc.errors(include_input=False, include_context=False, include_url=False)
                save()
                print(json.dumps({"case": case["id"], "phase": row["phase"], "error": row.get("error_type"), "target_groups": row.get("target_groups"), "statuses": [x["answer"]["status"] for x in row.get("responses", [])]}), flush=True)
    finally:
        generator.client.close()
        embedder.client.close()


if __name__ == "__main__":
    main()
