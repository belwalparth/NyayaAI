"""Evaluate OpenAI generation on the saved labelled question set; no fresh retrieval."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import mean, median
import time

from backend.generation.answers import PRESENTATION_VERSION, GenerationError, make_evidence
from backend.generation.openai_provider import (
    OPENAI_CONTEXT_BYTE_BUDGET, OPENAI_OUTPUT_SCHEMA_VERSION, OpenAIGenerator, OpenAISettings, prepare_openai_request,
)
from backend.generation.replay import load_replay
from backend.generation.spans import SPAN_PROMPT_VERSION
from backend.retrieval.corpus import RetrievalError, load_corpus
from backend.retrieval.evaluation import load_questions


PUBLIC_QUESTIONS_SHA256 = "ebd7b3266e28173c653846abc9da71f94dd0d01f18f5d340fbdfc6ac055e10bb"


def prepare_cases(questions_path: Path, report_path: Path, corpus, settings: OpenAISettings) -> list:
    questions = load_questions(questions_path)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if (report.get("questions_sha256") != sha256(questions_path.read_bytes()).hexdigest()
            or [q["id"] for q in questions] != [r["id"] for r in report["results"]]):
        raise GenerationError("Question set/hash/order must match the saved retrieval report.")
    available = {(s.source.document_id, s.section_number) for s in corpus.sections}
    cases = []
    for question in questions:
        targets = {(t["document_id"], t["section_number"]) for t in question["expected_evidence"]}
        if not targets <= available:
            raise GenerationError("A provisional evidence target is absent from the selected corpus.")
        text, retrieval = load_replay(report_path, question["id"], corpus, top_k=5)
        if text != question["question"]:
            raise GenerationError("Question text differs from the saved retrieval report.")
        evidence = make_evidence(retrieval)
        payload = prepare_openai_request(text, evidence, settings)
        supplied = {(e.source["document_id"], e.section_number) for e in evidence}
        row = {"id": question["id"], "question": text, "category": question.get("category", "baseline"),
               "expected_behavior": question.get("expected_behavior", "retrieve"),
               "expected_status": "insufficient_evidence" if question.get("expected_behavior") == "abstain" else "answered",
               "expected_evidence": question["expected_evidence"], "label_status": question["label_status"],
               "top_k": 5, "supplied_sections": [e.section_number for e in evidence],
               "expected_sections_present": targets <= supplied if targets else None,
               "messages_sha256": sha256(json.dumps(payload["input"], ensure_ascii=False).encode("utf-8")).hexdigest()}
        cases.append((row, evidence))
    return cases


def summarize(rows: list[dict]) -> dict:
    completed = [r for r in rows if "result" in r]
    supported = [r for r in rows if r["expected_behavior"] == "retrieve"]
    unsupported = [r for r in rows if r["expected_behavior"] == "abstain"]
    matches = sum(r.get("status_matches_expectation", False) for r in rows)
    return {"questions": len(rows), "validated_answers": len(completed),
            "errors": sum("error" in r for r in rows), "expected_status_matches": matches,
            "status_agreement_over_all_questions": matches / len(rows) if rows else None,
            "supported_questions": len(supported),
            "supported_answered": sum(r.get("observed_status") == "answered" for r in supported),
            "unsupported_questions": len(unsupported),
            "unsupported_abstained": sum(r.get("observed_status") == "insufficient_evidence" for r in unsupported),
            "unsupported_abstention_rate_over_all_unsupported":
                sum(r.get("observed_status") == "insufficient_evidence" for r in unsupported) / len(unsupported) if unsupported else None,
            "mean_validated_seconds": mean(r["elapsed_seconds"] for r in completed) if completed else None,
            "median_validated_seconds": median(r["elapsed_seconds"] for r in completed) if completed else None,
            "supported_answers_citing_all_target_sections": sum(r.get("all_expected_sections_cited", False) for r in supported)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    base = "data/processed/consumer_protection_2019"
    parser.add_argument("--questions", type=Path, default=Path(base + ".questions-expanded.jsonl"))
    parser.add_argument("--report", type=Path, default=Path("data/reports/consumer_protection_2019.retrieval-expanded.json"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--include-audit", action="store_true", help="Include validated raw quotations in the explicit evaluation report")
    parser.add_argument("--allow-provisional", action="store_true")
    parser.add_argument("--diagnostic-case", action="append", help="Select a public benchmark ID; captures rejected text only for this diagnostic run")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    try:
        if args.output and (args.output.exists() or not args.output.parent.is_dir()):
            raise GenerationError("Output must be a new file in an existing directory.")
        if args.include_audit and not args.output:
            raise GenerationError("Quotation audits require an explicit new --output file.")
        settings = OpenAISettings()
        corpus = load_corpus(Path(base + ".pages.jsonl"), Path(base + ".sections.jsonl"), Path(base + ".chunks.jsonl"))
        cases = prepare_cases(args.questions, args.report, corpus, settings)
        if args.diagnostic_case:
            if sha256(args.questions.read_bytes()).hexdigest() != PUBLIC_QUESTIONS_SHA256:
                raise GenerationError("Rejected-output diagnostics are restricted to the unchanged public 32-question set.")
            selected = set(args.diagnostic_case)
            if not selected <= {row["id"] for row, _ in cases}:
                raise GenerationError("Unknown public diagnostic question ID.")
            if args.live and not args.output:
                raise GenerationError("Live diagnostics need a new --output file; rejected text is never printed.")
            cases = [(row, evidence) for row, evidence in cases if row["id"] in selected]
        if args.live and not args.allow_provisional and any(r["label_status"] == "provisional" for r, _ in cases):
            raise GenerationError("Use --allow-provisional to acknowledge the unreviewed labels.")
        generator = OpenAIGenerator(settings, os.environ.get("OPENAI_API_KEY", ""),
                                    capture_rejected_output=bool(args.diagnostic_case)) if args.live else None
        rows = []
        for row, evidence in cases:
            started = time.perf_counter()
            if args.live:
                try:
                    result = (generator.generate(row["question"], evidence, include_audit=True) if args.include_audit
                              else generator.generate(row["question"], evidence))
                    row["result"] = result
                    row["observed_status"] = result["answer"]["status"]
                    row["status_matches_expectation"] = row["observed_status"] == row["expected_status"]
                    cited = {(s["source"]["document_id"], s["section_number"]) for s in result["sources"]}
                    targets = {(t["document_id"], t["section_number"]) for t in row["expected_evidence"]}
                    row["all_expected_sections_cited"] = targets <= cited if targets else None
                except GenerationError as exc:
                    row["error"] = str(exc)
                    if args.diagnostic_case and generator.last_rejected_output is not None:
                        row["rejected_output_unvalidated"] = generator.last_rejected_output
                row["usage"] = generator.last_usage
            else:
                row["preflight_passed"] = True
            row["elapsed_seconds"] = time.perf_counter() - started
            rows.append(row)
            print(json.dumps({"id": row["id"], "validated": "result" in row,
                              "status": row.get("observed_status"), "error": row.get("error")}), flush=True)
        usage = [r["usage"] for r in rows if r.get("usage")]
        report = {"provider": "openai", "model": settings.model, "reasoning_effort": "none",
                  "output_schema_version": OPENAI_OUTPUT_SCHEMA_VERSION, "max_output_tokens": settings.max_output_tokens,
                  "prompt_version": SPAN_PROMPT_VERSION,
                  "presentation_version": PRESENTATION_VERSION, "quotation_audit_included": args.include_audit,
                  "context_byte_budget": OPENAI_CONTEXT_BYTE_BUDGET, "top_k": 5,
                  "recorded_at_utc": datetime.now(timezone.utc).isoformat(), "corpus_id": corpus.corpus_id,
                  "questions_sha256": sha256(args.questions.read_bytes()).hexdigest(),
                  "retrieval_report_sha256": sha256(args.report.read_bytes()).hexdigest(),
                  "generation_run": args.live, "paid_api_calls": args.live,
                  "rejected_output_diagnostics": bool(args.diagnostic_case),
                  "attempted_generation_requests": len(rows) if args.live else 0,
                  "labels_provisional": any(r["label_status"] == "provisional" for r in rows),
                  "expected_status_note": "answered/insufficient_evidence derived from provisional retrieve/abstain labels; not reviewed answer labels.",
                  "not_legal_validation": True, "claim_support_verified": False,
                  "summary": summarize(rows) if args.live else {"preflight_passed": len(rows)},
                  "by_category": {c: summarize([r for r in rows if r["category"] == c]) for c in sorted({r["category"] for r in rows})} if args.live else {},
                  "token_usage": {"responses_with_usage": len(usage),
                                  "input_tokens": sum(u["input_tokens"] for u in usage),
                                  "output_tokens": sum(u["output_tokens"] for u in usage)},
                  "scope_note": ("Selected public diagnostic cases" if args.diagnostic_case else "All labelled questions")
                                + "; top-5 replay with full parents. Errors count against status agreement and abstention; citation matching and target coverage do not prove claim support. No additional clarification or injection cases added.",
                  "cases": rows}
        if args.output:
            with args.output.open("x", encoding="utf-8") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        print(json.dumps({k: v for k, v in report.items() if k != "cases"}, ensure_ascii=False, indent=2))
    except (GenerationError, RetrievalError, OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Expanded generation evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
