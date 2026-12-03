"""Explicit free-only OpenRouter probes, sharing the existing prompt and validator."""

from dataclasses import dataclass

from openai import OpenAI, OpenAIError

from backend.generation.answers import ANSWER_SCHEMA, Evidence, GenerationError, display_result, validate_answer
from backend.generation.ollama import OUTPUT_SCHEMA_VERSION, OllamaSettings, prepare_request


FREE_MODELS = ("liquid/lfm-3-1.7b:free", "nvidia/nemotron-3.5-super-vl:free")


@dataclass(frozen=True)
class OpenRouterSettings:
    model: str = FREE_MODELS[0]
    max_output_tokens: int = 900
    timeout_seconds: float = 180

    def __post_init__(self) -> None:
        if self.model not in FREE_MODELS:
            raise GenerationError("Select one of the reviewed explicit free OpenRouter model IDs.")
        if (type(self.max_output_tokens) is not int or not 128 <= self.max_output_tokens <= 2048
                or not 1 <= self.timeout_seconds <= 600):
            raise GenerationError("Invalid OpenRouter output or timeout limits.")


def prepare_openrouter_request(question: str, evidence: tuple[Evidence, ...], settings: OpenRouterSettings) -> dict:
    shared = prepare_request(question, evidence, OllamaSettings(num_predict=settings.max_output_tokens))
    return {"model": settings.model, "messages": shared["messages"], "max_tokens": settings.max_output_tokens,
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "legal_answer", "strict": True, "schema": ANSWER_SCHEMA}},
            "extra_body": {"provider": {"require_parameters": True, "allow_fallbacks": False,
                                        "max_price": {"prompt": 0, "completion": 0, "request": 0}},
                           "reasoning": {"enabled": settings.model == FREE_MODELS[0]}, "plugins": []}}


class OpenRouterGenerator:
    def __init__(self, settings: OpenRouterSettings, api_key: str):
        if not api_key.strip():
            raise GenerationError("Set OPENROUTER_API_KEY in the runtime environment for live generation.")
        self.settings = settings
        self.client = OpenAI(api_key=api_key, base_url="https://openrouter.ai/api/v1",
                             timeout=settings.timeout_seconds, max_retries=0)
        self.last_usage: dict | None = None

    def generate(self, question: str, evidence: tuple[Evidence, ...], *, include_audit: bool = False) -> dict:
        self.last_usage = None
        payload = prepare_openrouter_request(question, evidence, self.settings)
        try:
            response = self.client.chat.completions.create(**payload)
        except OpenAIError as exc:
            raise GenerationError(f"OpenRouter request failed ({type(exc).__name__}, "
                                  f"HTTP {getattr(exc, 'status_code', None)}). "
                                  "Check free-provider availability, key, quota and connectivity. No retry was made.") from None
        self.last_usage = response.usage.model_dump() if response.usage else None
        # OpenRouter may omit the routing-only :free suffix in its response ID.
        if response.model not in {self.settings.model, self.settings.model.removesuffix(":free")}:
            raise GenerationError("OpenRouter returned an unexpected model; answer rejected.")
        if len(response.choices) != 1 or response.choices[0].finish_reason != "stop":
            raise GenerationError("OpenRouter response was incomplete, truncated or empty.")
        message = response.choices[0].message
        if message.refusal or not isinstance(message.content, str) or not message.content:
            raise GenerationError("OpenRouter response was refused or empty.")
        answer = validate_answer(message.content, evidence)
        return {**display_result(answer, evidence, include_audit=include_audit), "provider": "openrouter", "model": response.model,
                "requested_model": self.settings.model, "output_schema_version": OUTPUT_SCHEMA_VERSION,
                "max_output_tokens": self.settings.max_output_tokens, "usage": self.last_usage,
                "upstream_provider": getattr(response, "provider", None),
                "reasoning_enabled": payload["extra_body"]["reasoning"]["enabled"], "free_only": True}
