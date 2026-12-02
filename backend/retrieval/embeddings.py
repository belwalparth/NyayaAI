"""Token preflight and a small explicit OpenAI embedding client."""

from dataclasses import dataclass
import math
from numbers import Real
from typing import Protocol

from openai import OpenAI, OpenAIError
import tiktoken

from backend.retrieval.corpus import RetrievalError


@dataclass(frozen=True)
class EmbeddingSpec:
    model: str = "text-embedding-3-small"
    dimensions: int = 1536
    provider: str = "openai"

    def __post_init__(self) -> None:
        if self.model not in {"text-embedding-3-small", "text-embedding-3-large"}:
            raise RetrievalError("Unsupported embedding model; add an explicit reviewed model configuration.")
        if type(self.dimensions) is not int or self.dimensions != 1536:
            raise RetrievalError("This schema supports 1536-dimensional embeddings only.")
        if self.provider not in {"openai", "synthetic-test"}:
            raise RetrievalError("Unsupported embedding provider.")


class Embedder(Protocol):
    def embed(self, texts: list[str], spec: EmbeddingSpec) -> list[list[float]]: ...


def token_counts(texts: list[str], spec: EmbeddingSpec) -> list[int]:
    encoding = tiktoken.encoding_for_model(spec.model)
    counts = []
    for text in texts:
        if not isinstance(text, str) or not text.strip():
            raise RetrievalError("Embedding inputs must be non-empty strings.")
        count = len(encoding.encode(text, disallowed_special=()))
        if count > 8192:
            raise RetrievalError("Embedding input exceeds 8192 tokens; review its boundaries instead of truncating.")
        counts.append(count)
    return counts


def validate_vector(vector: list[float], dimensions: int) -> list[float]:
    if len(vector) != dimensions:
        raise RetrievalError("Embedding dimensions do not match the selected configuration.")
    if any(isinstance(value, bool) or not isinstance(value, Real)
           or not math.isfinite(value) for value in vector):
        raise RetrievalError("Embedding must contain finite numeric values.")
    values = [float(value) for value in vector]
    # pgvector stores float32 values. Reject overflow and vectors which become zero
    # after conversion rather than allowing undefined cosine distances.
    if any(abs(value) > 3.402823466e38 for value in values):
        raise RetrievalError("Embedding values exceed pgvector float32 range.")
    if max((abs(value) for value in values), default=0) < 1.175494351e-38:
        raise RetrievalError("Embedding must have a non-zero representable magnitude.")
    return values


class OpenAIEmbedder:
    def __init__(self, api_key: str) -> None:
        if not api_key.strip():
            raise RetrievalError("Set OPENAI_API_KEY in the local runtime environment for live requests.")
        # Explicit endpoint avoids accidentally forwarding text to an alternate
        # OPENAI_BASE_URL. No request bodies, keys or user questions are logged here.
        self.client = OpenAI(api_key=api_key, base_url="https://api.openai.com/v1",
                             timeout=30.0, max_retries=0)

    def embed(self, texts: list[str], spec: EmbeddingSpec) -> list[list[float]]:
        if spec.provider != "openai":
            raise RetrievalError("The live client cannot create synthetic-test embeddings.")
        token_counts(texts, spec)  # Validate every input before the first request.
        results = []
        # One input per request keeps response mapping and per-input failures clear.
        # The caller persists each successful input so a rerun resumes safely.
        try:
            for text in texts:
                response = self.client.embeddings.create(model=spec.model, dimensions=spec.dimensions,
                                                         input=[text], encoding_format="float")
                if response.model != spec.model or len(response.data) != 1 or response.data[0].index != 0:
                    raise RetrievalError("Embedding response model or input mapping is inconsistent.")
                results.append(validate_vector(response.data[0].embedding, spec.dimensions))
        except OpenAIError as exc:
            raise RetrievalError("Embedding provider request failed; check credentials, quota and connectivity. No retry was made.") from exc
        return results
