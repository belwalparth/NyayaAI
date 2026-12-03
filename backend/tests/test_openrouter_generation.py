"""Offline free-only routing and validation checks."""

import json
from types import SimpleNamespace

import pytest

from backend.generation.answers import LIMITATION_NOTICES, Evidence, GenerationError
from backend.generation.ollama import OllamaSettings, prepare_request
from backend.generation.openrouter_provider import (
    FREE_MODELS, OpenRouterGenerator, OpenRouterSettings, prepare_openrouter_request,
)
from scripts import evaluate_generation


@pytest.fixture
def evidence():
    return (Evidence("E1", "s1", "A fictional source with a material condition.", {}, 1, [], []),)


def test_only_explicit_reviewed_free_models_are_enabled(evidence):
    with pytest.raises(GenerationError):
        OpenRouterSettings(model="openai/gpt-6-luna")
    with pytest.raises(GenerationError):
        OpenRouterSettings(model="openrouter/free")
    payload = prepare_openrouter_request("Test?", evidence, OpenRouterSettings())
    assert payload["messages"] == prepare_request("Test?", evidence, OllamaSettings())["messages"]
    assert payload["extra_body"]["provider"] == {
        "require_parameters": True, "allow_fallbacks": False,
        "max_price": {"prompt": 0, "completion": 0, "request": 0}}
    assert payload["extra_body"]["plugins"] == []
    assert payload["extra_body"]["reasoning"]["enabled"] is True
    other = prepare_openrouter_request("Test?", evidence, OpenRouterSettings(model=FREE_MODELS[1]))
    assert other["extra_body"]["reasoning"]["enabled"] is False


@pytest.mark.parametrize("kind", ["valid", "base-id", "wrong-model", "truncated", "bad-background", "refused"])
def test_router_validates_output_and_never_retries(evidence, kind):
    answer = {"status": "needs_clarification", "claims": [],
              "background": [{"text": "A fictional condition.", "evidence": [
                  {"id": "E999" if kind == "bad-background" else "E1",
                   "supporting_quote": "with a material condition."}]}],
              "clarifying_questions": ["Which material facts apply?"], "limitations": [LIMITATION_NOTICES[0]]}
    message = SimpleNamespace(content=json.dumps(answer), refusal="refused" if kind == "refused" else None)
    response = SimpleNamespace(model="wrong" if kind == "wrong-model" else
        FREE_MODELS[0].removesuffix(":free") if kind == "base-id" else FREE_MODELS[0], usage=None,
        choices=[SimpleNamespace(finish_reason="length" if kind == "truncated" else "stop", message=message)])
    generator = OpenRouterGenerator(OpenRouterSettings(), "fake-test-key")
    calls = []
    def create(**kwargs):
        calls.append(kwargs)
        return response
    generator.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    if kind in {"valid", "base-id"}:
        assert generator.generate("Test?", evidence)["sources"][0]["id"] == "E1"
    else:
        with pytest.raises(GenerationError):
            generator.generate("Test?", evidence)
    assert len(calls) == 1


def test_router_preflight_needs_no_key_or_provider_client(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["evaluate_generation", "--provider", "openrouter"])
    monkeypatch.setattr(evaluate_generation, "OpenRouterGenerator", lambda *a: pytest.fail("Preflight made client"))
    evaluate_generation.main()
    output = capsys.readouterr().out
    report = json.loads(output[output.index("\n{\n") + 1:])
    assert report["free_only"] and not report["paid_api_calls"]
    assert all(row["preflight_passed"] for row in report["cases"])
