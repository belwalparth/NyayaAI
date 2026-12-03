"""Small explicit retrieval metrics for labelled evidence targets."""

import json
from pathlib import Path
from statistics import mean

from backend.retrieval.corpus import RetrievalError


def load_questions(path: Path) -> list[dict]:
    try:
        questions = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        ids = set()
        for question in questions:
            if (not isinstance(question, dict) or not isinstance(question.get("id"), str)
                    or not question["id"].strip() or question["id"] in ids or not isinstance(question.get("question"), str)
                    or not question["question"].strip()
                    or question.get("label_status") not in {"provisional", "reviewed"}
                    or not isinstance(question.get("expected_evidence"), list)):
                raise RetrievalError("Invalid or duplicate evaluation question.")
            behavior = question.get("expected_behavior", "retrieve")
            if (behavior not in {"retrieve", "abstain"}
                    or (behavior == "retrieve" and not question["expected_evidence"])
                    or (behavior == "abstain" and question["expected_evidence"])
                    or (behavior == "abstain" and not question.get("reason", "").strip())
                    or not isinstance(question.get("category", "baseline"), str)
                    or not question.get("category", "baseline").strip()):
                raise RetrievalError("Evidence labels must match the expected behavior; abstention cases need a reason.")
            ids.add(question["id"])
            for target in question["expected_evidence"]:
                if (not isinstance(target, dict) or not isinstance(target.get("document_id"), str) or not target["document_id"]
                        or type(target.get("section_number")) is not int or target["section_number"] < 1):
                    raise RetrievalError("Invalid evaluation evidence target.")
        if not questions:
            raise RetrievalError("Evaluation questions must not be empty.")
        return questions
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        if isinstance(exc, RetrievalError):
            raise
        raise RetrievalError("Cannot load evaluation questions.") from exc


def score_ranking(expected: set[tuple[str, int]], ranked: list[tuple[str, int]]) -> dict[str, float]:
    if not expected:
        raise RetrievalError("Evaluation requires non-empty expected evidence.")
    recall = len(expected.intersection(ranked)) / len(expected)
    first_rank = next((rank for rank, target in enumerate(ranked, 1) if target in expected), None)
    return {"recall_at_k": recall, "reciprocal_rank_at_k": 1 / first_rank if first_rank else 0.0}


def summarize_results(results: list[dict]) -> dict:
    """Unsupported questions have no retrieval target, never a free pass or a miss."""
    scored = [row for row in results if row["expected_behavior"] == "retrieve"]
    return {
        "questions": len(results),
        "scored_questions": len(scored),
        "unsupported_questions": len(results) - len(scored),
        "mean_recall_at_k": sum(row["recall_at_k"] for row in scored) / len(scored) if scored else None,
        "mrr_at_k": sum(row["reciprocal_rank_at_k"] for row in scored) / len(scored) if scored else None,
        "abstention_accuracy": None,
    }


def score_case(question: dict, chunks: list[dict], parents: tuple[dict, ...]) -> dict:
    expected = {(t["document_id"], t["section_number"]) for t in question["expected_evidence"]}
    ranked = [(c["source"]["document_id"], c["section_number"]) for c in chunks]
    metrics = score_ranking(expected, ranked) if expected else {"recall_at_k": None, "reciprocal_rank_at_k": None}
    return {"id": question["id"], "question": question["question"], "category": question.get("category", "baseline"),
            "expected_behavior": question.get("expected_behavior", "retrieve"),
            "expected_evidence": question["expected_evidence"], **metrics,
            "recall_at_1": score_ranking(expected, ranked[:1])["recall_at_k"] if expected else None,
            "selected_parent_characters": sum(len(p["text"]) for p in parents),
            "parent_count": len(parents), "ranked_sections": [c["section_number"] for c in chunks],
            "ranked_chunk_ids": [c["chunk_id"] for c in chunks]}


def summarize_rankings(rows: list[dict]) -> dict:
    scored = [r for r in rows if r["expected_behavior"] == "retrieve"]
    return {**summarize_results(rows),
            "mean_recall_at_1": mean(r["recall_at_1"] for r in scored) if scored else None,
            "mean_supported_parent_characters": mean(r["selected_parent_characters"] for r in scored) if scored else None}
