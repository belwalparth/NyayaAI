"""Compare two saved probe runs without making any model requests."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, median


def compare_reports(baseline: dict, candidate: dict) -> dict:
    for key in ("corpus_id", "retrieval_report_sha256", "output_schema_version", "num_predict"):
        if key not in baseline or baseline[key] != candidate.get(key):
            raise ValueError(f"Reports differ in {key}; comparison refused.")
    left = {row["case"]: row for row in baseline["cases"]}
    right = {row["case"]: row for row in candidate["cases"]}
    if not left or left.keys() != right.keys() or len(left) != len(baseline["cases"]) or len(right) != len(candidate["cases"]):
        raise ValueError("Reports must contain the same unique probe cases.")
    rows = []
    for name, a in left.items():
        b = right[name]
        if a.get("messages_sha256") and b.get("messages_sha256") and a["messages_sha256"] != b["messages_sha256"]:
            raise ValueError(f"Probe {name} differs in message hash; comparison refused.")
        for key in ("question", "question_id", "expected_status", "top_k", "synthetic_source_mutation"):
            if a[key] != b[key]:
                raise ValueError(f"Probe {name} differs in {key}; comparison refused.")
        rows.append({"case": name, "expected_status": a["expected_status"],
                     "baseline_status": a.get("observed_status"), "candidate_status": b.get("observed_status"),
                     "baseline_seconds": a["elapsed_seconds"], "candidate_seconds": b["elapsed_seconds"],
                     "baseline_error": a.get("error"), "candidate_error": b.get("error")})

    def summary(report: dict) -> dict:
        completed = [row for row in report["cases"] if "result" in row]
        times = [row["elapsed_seconds"] for row in completed]
        return {"provider": report["provider"], "model": report["model"], "attempted": len(report["cases"]),
                "validated": len(completed), "expected_status_matches": sum(row["status_matches_expectation"] for row in completed),
                "mean_completed_seconds": mean(times) if times else None,
                "median_completed_seconds": median(times) if times else None}

    return {"baseline": summary(baseline), "candidate": summary(candidate), "cases": rows,
            "not_legal_validation": True, "claim_support_verified": False,
            "limitations": ["Four curated top-1 probes; not a general accuracy estimate.",
                            "Same saved corpus, retrieval report, questions and output limits.",
                            "Message hashes must match when present in both reports; historical runs may lack hashes.",
                            "Provider grammars and tokenizers differ; both use the same local validator.",
                            "Local timings may include model loading; API timings include network and routing time.",
                            "Errors are failures, not successful abstentions. Claim support needs separate review."]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = compare_reports(json.loads(args.baseline.read_text(encoding="utf-8")),
                                 json.loads(args.candidate.read_text(encoding="utf-8")))
        report["input_sha256"] = {"baseline": sha256(args.baseline.read_bytes()).hexdigest(),
                                   "candidate": sha256(args.candidate.read_bytes()).hexdigest()}
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"Comparison failed: {exc}\n")


if __name__ == "__main__":
    main()
