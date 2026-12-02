"""Small explicit retrieval metrics for labelled evidence targets."""

import json
from pathlib import Path

from backend.retrieval.corpus import RetrievalError


def load_questions(path: Path) -> list[dict]:
    try:
        questions = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        ids = set()
        for question in questions:
            if (not isinstance(question, dict) or not isinstance(question.get("id"), str)
                    or question["id"] in ids or not isinstance(question.get("question"), str)
                    or not question["question"].strip()
                    or question.get("label_status") not in {"provisional", "reviewed"}
                    or not isinstance(question.get("expected_evidence"), list)
                    or not question["expected_evidence"]):
                raise RetrievalError("Invalid or duplicate evaluation question.")
            ids.add(question["id"])
            for target in question["expected_evidence"]:
                if (not isinstance(target.get("document_id"), str) or not target["document_id"]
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
