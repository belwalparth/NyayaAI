"""Small, explicit OpenAI adapter sharing the local prompt and answer validator."""

from dataclasses import dataclass
import json

from openai import OpenAI, OpenAIError

from backend.generation.answers import ANSWER_SCHEMA, Evidence, GenerationError, display_result, validate_answer
from backend.generation.ollama import OUTPUT_SCHEMA_VERSION, build_messages


DEFAULT_OPENAI_MODEL = "gpt-6-luna"
# Conservative byte-based application cap, well below Luna's context capacity.
# Unlike the local model's 8K budget, this admits complete long legal sections.
OPENAI_CONTEXT_BYTE_BUDGET = 65_536


@dataclass(frozen=True)
class OpenAISettings:
    model: str = DEFAULT_OPENAI_MODEL
    max_output_tokens: int = 900
    timeout_seconds: float = 180

    def __post_init__(self) -> None:
        if self.model != DEFAULT_OPENAI_MODEL:
            raise GenerationError("Only the reviewed small-model configuration gpt-6-luna is enabled.")
        if (type(self.max_output_tokens) is not int or not 128 <= self.max_output_tokens <= 2048
                or not 1 <= self.timeout_seconds <= 600):
            raise GenerationError("Invalid OpenAI output or timeout limits.")


def prepare_openai_request(question: str, evidence: tuple[Evidence, ...], settings: OpenAISettings) -> dict:
    messages = build_messages(question, evidence)
    bound = len(json.dumps({"messages": messages, "schema": ANSWER_SCHEMA}, ensure_ascii=False).encode("utf-8")) + 512
    if bound + settings.max_output_tokens > OPENAI_CONTEXT_BYTE_BUDGET:
        raise GenerationError("Full evidence exceeds the conservative OpenAI context budget; parents were not truncated.")
    # OpenAI disallows root anyOf. Status invariants remain enforced locally by
    # validate_answer; record this grammar difference rather than changing Qwen.
    return {"model": settings.model, "input": messages, "store": False,
            "reasoning": {"effort": "none"}, "max_output_tokens": settings.max_output_tokens,
            "text": {"format": {"type": "json_schema", "name": "legal_answer",
                                "strict": True, "schema": ANSWER_SCHEMA}}}


class OpenAIGenerator:
    def __init__(self, settings: OpenAISettings, api_key: str, *, capture_rejected_output: bool = False):
        if not api_key.strip():
            raise GenerationError("Set OPENAI_API_KEY in the runtime environment for live generation.")
        self.settings = settings
        self.client = OpenAI(api_key=api_key, base_url="https://api.openai.com/v1",
                             timeout=settings.timeout_seconds, max_retries=0)
        self.last_usage: dict | None = None
        self.capture_rejected_output = capture_rejected_output
        self.last_rejected_output: str | None = None

    def generate(self, question: str, evidence: tuple[Evidence, ...]) -> dict:
        self.last_usage = None
        self.last_rejected_output = None
        payload = prepare_openai_request(question, evidence, self.settings)
        try:
            response = self.client.responses.create(**payload)
        except OpenAIError as exc:
            # Do not persist provider messages, request bodies or credentials.
            status = getattr(exc, "status_code", None)
            raise GenerationError(f"OpenAI request failed ({type(exc).__name__}, HTTP {status}). "
                                  "Check credentials, access, quota and connectivity. No retry was made.") from None
        self.last_usage = response.usage.model_dump() if response.usage else None
        if response.status != "completed" or not response.output_text:
            raise GenerationError("OpenAI response was incomplete, refused or empty.")
        if any(getattr(part, "type", None) == "refusal"
               for item in response.output for part in getattr(item, "content", [])):
            raise GenerationError("OpenAI refused the request.")
        try:
            answer = validate_answer(response.output_text, evidence)
        except GenerationError:
            # Explicit public-evaluation opt-in only. Never render this as an answer.
            if self.capture_rejected_output:
                self.last_rejected_output = response.output_text
            raise
        return {**display_result(answer, evidence), "provider": "openai", "model": response.model,
                "requested_model": self.settings.model, "output_schema_version": OUTPUT_SCHEMA_VERSION,
                "reasoning_effort": "none", "max_output_tokens": self.settings.max_output_tokens,
                "usage": self.last_usage, "store": False}
