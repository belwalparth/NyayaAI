"""Replay ranked chunk IDs using full text from validated local corpus artifacts."""

from dataclasses import asdict
from hashlib import sha256
import json
import math
from pathlib import Path

from backend.generation.answers import GenerationError
from backend.retrieval.corpus import Corpus
from backend.retrieval.evaluation import load_questions
from backend.retrieval.search import Match, SearchResult


def load_evaluation_replays(questions_path: Path, report_path: Path,
                            corpus: Corpus) -> tuple[list[dict], int, tuple[SearchResult, ...]]:
    """Bind comparison inputs to the exact saved questions and validated snapshot."""
    questions = load_questions(questions_path)
    saved = json.loads(report_path.read_text(encoding="utf-8"))
    if (saved["questions_sha256"] != sha256(questions_path.read_bytes()).hexdigest()
            or [r["id"] for r in saved["results"]] != [q["id"] for q in questions]):
        raise GenerationError("Question hash and ordered IDs must match the saved vector report.")
    top_k = saved["top_k"]
    replays = []
    for question in questions:
        text, vector = load_replay(report_path, question["id"], corpus, top_k=top_k)
        if text != question["question"]:
            raise GenerationError("Saved and labelled question text differ.")
        replays.append(vector)
    return questions, top_k, tuple(replays)


def load_replay(path: Path, question_id: str, corpus: Corpus, *, top_k: int = 5) -> tuple[str, SearchResult]:
    if type(top_k) is not int or not 1 <= top_k <= 20:
        raise GenerationError("top_k must be between 1 and 20.")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        if report["corpus_ids"] != [corpus.corpus_id]:
            raise GenerationError("Replay report does not select the validated local snapshot.")
        rows = [row for row in report["results"] if row["id"] == question_id]
        if len(rows) != 1 or not isinstance(rows[0]["question"], str) or not rows[0]["question"].strip():
            raise GenerationError("Choose exactly one known benchmark question ID.")
        selected = rows[0]["matches"]
        if not isinstance(selected, list) or not selected or top_k > len(selected):
            raise GenerationError("Replay lacks the requested number of ranked matches.")
        chunks = {chunk.chunk_id: chunk for chunk in corpus.chunks}
        parents = {section.section_id: section for section in corpus.sections}
        matches, expanded, seen = [], {}, set()
        for record in selected[:top_k]:
            chunk = chunks[record["chunk_id"]]
            score = record["similarity"]
            if (chunk.chunk_id in seen or record["section_number"] != chunk.section_number
                    or isinstance(score, bool) or not isinstance(score, (int, float))
                    or not math.isfinite(score) or not -1 <= score <= 1):
                raise GenerationError("Replay contains inconsistent or duplicate matches.")
            seen.add(chunk.chunk_id)
            matches.append(Match(corpus.corpus_id, asdict(chunk), float(score)))
            expanded.setdefault(chunk.parent_section_id, asdict(parents[chunk.parent_section_id]))
        return rows[0]["question"], SearchResult(
            (corpus.corpus_id,), "openai", report["model"], tuple(matches), tuple(expanded.values()),
            ("replayed_ranking_not_fresh_retrieval", "current_law_coverage_not_verified",
             "cross_section_dependencies_not_resolved", "retrieved_text_is_untrusted_data"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        if isinstance(exc, GenerationError):
            raise
        raise GenerationError("Cannot replay report; check question ID, snapshot and ranked chunk IDs.") from exc
