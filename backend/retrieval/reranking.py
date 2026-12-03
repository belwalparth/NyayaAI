"""Optional CPU cross-encoder experiment; never changes source text or vector scores."""

from dataclasses import dataclass
import math
from pathlib import Path
from time import perf_counter

from backend.retrieval.corpus import RetrievalError
from backend.retrieval.search import SearchResult


MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
MAX_LENGTH = 512
STRIDE = 64


@dataclass(frozen=True)
class RerankedMatch:
    corpus_id: str
    chunk: dict
    cosine_similarity: float
    reranker_score: float
    vector_rank: int
    window_count: int


@dataclass(frozen=True)
class RerankedResult:
    matches: tuple[RerankedMatch, ...]
    parent_sections: tuple[dict, ...]
    warnings: tuple[str, ...]
    elapsed_seconds: float


class LocalReranker:
    def __init__(self, cache_dir: Path, *, allow_download: bool = False) -> None:
        # Lazy imports keep the baseline and offline preflight dependency-light.
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as exc:
            raise RetrievalError("Install optional CPU dependencies: uv sync --extra reranker") from exc
        self.torch = torch
        torch.set_num_threads(2)
        options = dict(revision=REVISION, cache_dir=str(cache_dir), token=False,
                       trust_remote_code=False, local_files_only=not allow_download)
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL, **options)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            MODEL, use_safetensors=True, **options).to("cpu").eval()

    def score(self, question: str, text: str) -> tuple[float, int]:
        """Score every token window; retain the maximum raw relevance logit."""
        if not isinstance(question, str) or not question.strip() or not isinstance(text, str) or not text.strip():
            raise RetrievalError("Reranking needs a nonempty question and candidate text.")
        if len(question) > 10_000 or len(text) > 100_000:
            raise RetrievalError("Reranking input exceeds the bounded experiment size.")
        if len(self.tokenizer.encode(question, add_special_tokens=False)) > 128:
            raise RetrievalError("Reranking questions must fit 128 tokens; they are never silently truncated.")
        encoded = self.tokenizer(question, text, truncation="only_second", max_length=MAX_LENGTH,
                                 stride=STRIDE, return_overflowing_tokens=True, padding=False)
        count = len(encoded["input_ids"])
        if not 1 <= count <= 128:
            raise RetrievalError("Candidate requires too many reranking windows.")
        features = [{key: encoded[key][i] for key in self.tokenizer.model_input_names if key in encoded}
                    for i in range(count)]
        scores = []
        with self.torch.inference_mode():
            for start in range(0, count, 8):
                batch = self.tokenizer.pad(features[start:start + 8], padding=True, return_tensors="pt")
                logits = self.model(**batch).logits
                if logits.ndim != 2 or logits.shape[1] != 1:
                    raise RetrievalError("Reranker must return one relevance score per window.")
                scores.extend(logits[:, 0].tolist())
        if len(scores) != count or not all(math.isfinite(s) for s in scores):
            raise RetrievalError("Reranker returned invalid window scores.")
        return max(scores), count


def rerank(question: str, vector: SearchResult, scorer: LocalReranker) -> RerankedResult:
    """Reorder only the supplied candidates; ties preserve their vector rank."""
    if not 1 <= len(vector.matches) <= 20:
        raise RetrievalError("Reranking requires one to twenty retrieved candidates.")
    parents = {p["section_id"]: p for p in vector.parent_sections}
    seen, ranked = set(), []
    start = perf_counter()
    for rank, match in enumerate(vector.matches, 1):
        key = (match.corpus_id, match.chunk["chunk_id"])
        if (key in seen or match.corpus_id not in vector.corpus_ids
                or match.chunk["parent_section_id"] not in parents):
            raise RetrievalError("Reranking candidates must be unique, scoped and have full parents.")
        seen.add(key)
        score, windows = scorer.score(question, match.chunk["text"])
        if not math.isfinite(score) or type(windows) is not int or windows < 1:
            raise RetrievalError("Reranker returned invalid scores or window counts.")
        ranked.append(RerankedMatch(match.corpus_id, match.chunk, match.similarity, score, rank, windows))
    ranked.sort(key=lambda m: (-m.reranker_score, m.vector_rank))
    expanded = {m.chunk["parent_section_id"]: parents[m.chunk["parent_section_id"]] for m in ranked}
    return RerankedResult(tuple(ranked), tuple(expanded.values()),
                          tuple(sorted(set(vector.warnings) | {"reranker_logit_is_not_legal_confidence",
                              "maximum_window_score_may_favor_long_chunks"})), perf_counter() - start)
