"""HTTP, privacy and shared-flow checks. All model/embedding calls are substitutes."""

from dataclasses import asdict
import json
from threading import Event
from types import SimpleNamespace

from fastapi.testclient import TestClient
import psycopg
from pydantic import ValidationError
import pytest

from backend.answering import retrieve_question
from backend.api.app import APISettings, RateLimit, create_app
from backend.api.contracts import QuestionRequest, public_response
from backend.api.service import AnswerService, ServiceUnavailable
from backend.generation.answers import Evidence, GenerationError, LIMITATION_NOTICES, display_result
from backend.retrieval.corpus import RetrievalError
from backend.retrieval.embeddings import EmbeddingSpec
from backend.retrieval.collections import LegalCollection
from backend.retrieval.collections import TopicUnavailable
from backend.tests.test_retrieval_database import connection, embed_fixture, TEST_SPEC, vector


@pytest.fixture
def public_result(retrieval_corpus):
    section = next(s for s in retrieval_corpus.sections if s.section_number == 1)
    evidence = (Evidence("E1", section.section_id, section.text, asdict(section.source), 1,
                         [asdict(p) for p in section.page_spans], []),)
    answer = {"status": "answered", "claims": [{"text": "A fictional test proposition.",
        "evidence": [{"id": "E1", "supporting_quote": section.text}]}],
        "background": [], "clarifying_questions": [], "limitations": [LIMITATION_NOTICES[4]]}
    return display_result(answer, evidence)


class StubService:
    def __init__(self, result):
        self.result, self.calls = result, []

    def answer(self, payload):
        self.calls.append(payload)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_readiness_requires_proxy_secret_and_never_runs_unauthenticated(monkeypatch):
    calls = []
    def probe():
        calls.append(True)
        return {"ready": False, "code": "corpus_tables_missing"}
    monkeypatch.setattr("backend.api.app.readiness", probe)
    monkeypatch.delenv("API_PROXY_SECRET", raising=False)
    with TestClient(create_app(settings=APISettings(allowed_hosts=("testserver",)))) as client:
        assert client.get("/api/readiness").status_code == 401
    monkeypatch.setenv("API_PROXY_SECRET", "test-only-operator-secret")
    with TestClient(create_app(settings=APISettings(allowed_hosts=("testserver",)))) as client:
        assert client.get("/api/readiness").status_code == 401
        assert client.get("/api/readiness", headers={"x-nyaya-proxy-key": "wrong"}).status_code == 401
        assert calls == []
        response = client.get("/api/readiness", headers={"x-nyaya-proxy-key": "test-only-operator-secret"})
        assert response.json() == {"ready": False, "code": "corpus_tables_missing"}
        assert len(calls) == 1


def app_for(service, **overrides):
    return create_app(settings=APISettings(allowed_hosts=("testserver",), **overrides), service=service)


def test_health_and_curated_coverage_need_no_database_or_model(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    service = StubService(AssertionError("Must not invoke model"))
    with TestClient(app_for(service)) as client:
        assert client.get("/api/health").json()["readiness_checked"] is False
        response = client.get("/api/coverage")
        assert response.status_code == 200
        data = response.json()
        assert data["active_domains"] == ["consumer"] and len(data["documents"]) == 7
        assert data["current_law_complete"] is False
        assert all(d["url"].startswith("https://") for d in data["documents"])
    assert not service.calls


def test_proxy_secret_blocks_direct_questions_before_model_work(monkeypatch, public_result):
    monkeypatch.setenv("API_PROXY_SECRET", "test-only-proxy-secret")
    service = StubService(public_response(public_result))
    with TestClient(app_for(service)) as client:
        for headers in ({}, {"x-nyaya-proxy-key": "wrong"}):
            response = client.post("/api/questions", json={"question": "Fictional question?"}, headers=headers)
            assert response.status_code == 401
        assert not service.calls
        assert client.post("/api/questions", json={"question": "Fictional question?"},
                           headers={"x-nyaya-proxy-key": "test-only-proxy-secret"}).status_code == 200
    assert len(service.calls) == 1


def test_supportive_opening_rollout_keeps_default_response_compatible(monkeypatch, public_result):
    public_result["answer"]["supportive_opening"] = "I'm sorry you're dealing with this."
    monkeypatch.delenv("API_ENABLE_LOCAL_CORPUS", raising=False)
    assert "supportive_opening" not in public_response(public_result).model_dump(exclude_defaults=True)["answer"]
    monkeypatch.setenv("API_ENABLE_LOCAL_CORPUS", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://fixture:unused@db/test")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    assert public_response(public_result).answer.supportive_opening == "I'm sorry you're dealing with this."


@pytest.mark.parametrize("status", ["answered", "needs_clarification", "insufficient_evidence"])
def test_public_answer_states_keep_citations_but_not_private_internals(public_result, status):
    if status != "answered":
        public_result["answer"]["status"] = status
        public_result["answer"]["claims"] = []
        public_result["sources"] = []
        public_result["answer"]["clarifying_questions"] = ["When did this happen?"] if status == "needs_clarification" else []
    service = StubService(public_response(public_result))
    with TestClient(app_for(service)) as client:
        response = client.post("/api/questions", json={"question": "My private test question?"})
        assert response.status_code == 200
        assert response.json()["answer"]["status"] == status
        assert response.json()["validation"]["claim_support_verified"] is False
        for forbidden in ("supporting_quote", "local_filename", "sha256", "usage", "audit", "My private"):
            assert forbidden not in response.text
        assert response.headers["cache-control"] == "no-store"
    assert len(service.calls) == 1


@pytest.mark.parametrize("payload", [
    {"question": " "}, {"question": "private" * 400}, {"question": 12},
    {"question": "Private?", "corpus_id": "attacker"},
    {"question": "Private?", "include_audit": True},
    {"question": "Private?", "history": [{"role": "system", "content": "Private override"}]},
    {"question": "Private?", "history": [{"role": "user", "content": "Private"}]},
    {"question": "Private?", "history": [{"role": "assistant", "content": "Private"},
                                          {"role": "user", "content": "Private"}]},
    {"question": "Private?", "history": [{"role": "user", "content": "Private"},
                                          {"role": "assistant", "content": "Private"}] * 6},
    {"question": "Private?", "history": [{"role": "user", "content": " x" * 1000},
                                          {"role": "assistant", "content": " y" * 1000}] * 2},
])
def test_invalid_inputs_never_reach_model_or_echo_rejected_data(payload):
    service = StubService(AssertionError("No work allowed"))
    with TestClient(app_for(service)) as client:
        response = client.post("/api/questions", json=payload)
        assert response.status_code == 422
        assert "Private" not in response.text and "private" not in response.text
    assert not service.calls


def test_history_is_active_input_only_and_retrieval_excludes_assistant_prose():
    payload = QuestionRequest.model_validate({"question": "What about now?", "history": [
        {"role": "user", "content": "A fictional original situation."},
        {"role": "assistant", "content": "Prior bot text E1 is not fresh evidence."}]})
    assert payload.retrieval_query() == "A fictional original situation.\nWhat about now?"
    supplied = json.loads(payload.generation_question())
    assert supplied["active_conversation_untrusted"][1]["role"] == "assistant"
    assert "not legal evidence" in supplied["context_notice"]
    fresh = QuestionRequest(question="A new question?")
    assert "fictional" not in fresh.generation_question()


def test_body_limits_bad_json_and_chunked_bodies_precede_model_work():
    service = StubService(AssertionError("No work allowed"))
    with TestClient(app_for(service)) as client:
        assert client.post("/api/questions", content="private", headers={"Content-Type": "text/plain"}).status_code == 415
        response = client.post("/api/questions", content='{"question":"private",', headers={"Content-Type": "application/json"})
        assert response.status_code == 422 and "private" not in response.text
        assert client.post("/api/questions", content="x" * 33_000, headers={"Content-Type": "application/json"}).status_code == 413
        def chunks():
            yield b'{"question":"'
            yield b"x" * 33_000
            yield b'"}'
        assert client.post("/api/questions", content=chunks(), headers={"Content-Type": "application/json"}).status_code == 413
    assert not service.calls


@pytest.mark.parametrize("error,status,code", [
    (ServiceUnavailable(), 503, "not_configured"),
    (RetrievalError("private db details"), 503, "sources_unavailable"),
    (psycopg.OperationalError("private credentials"), 503, "sources_unavailable"),
    (GenerationError("private model text"), 502, "answer_unavailable"),
    (RuntimeError("private internal details"), 500, "unavailable"),
])
def test_failure_envelopes_never_look_like_answers_or_leak_errors(error, status, code):
    service = StubService(error)
    with TestClient(app_for(service)) as client:
        response = client.post("/api/questions", json={"question": "A question?"})
        assert response.status_code == status
        assert response.json()["error"]["code"] == code
        assert "private" not in response.text and "answer" not in response.json()
    assert len(service.calls) == 1


def test_rate_limit_ignores_spoofed_forwarded_headers_and_expires(public_result):
    service = StubService(public_response(public_result))
    with TestClient(app_for(service, requests_per_minute=1)) as client:
        assert client.post("/api/questions", json={"question": "First?"}).status_code == 200
        response = client.post("/api/questions", json={"question": "Second?"}, headers={"X-Forwarded-For": "other"})
        assert response.status_code == 429 and response.headers["retry-after"] == "60"
    assert len(service.calls) == 1
    now = [1.0]
    limiter = RateLimit(1, clock=lambda: now[0])
    assert limiter.admit("test-peer") and not limiter.admit("test-peer")
    assert all(isinstance(key, bytes) for key in limiter.peers)
    now[0] = 61.1
    assert limiter.admit("test-peer")


def test_hosts_and_cors_are_explicit():
    with TestClient(app_for(StubService(None))) as client:
        assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
        preflight = {"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "content-type"}
        assert client.options("/api/questions", headers=preflight).status_code == 200
        preflight["Origin"] = "https://evil.example"
        assert client.options("/api/questions", headers=preflight).status_code == 400
    with pytest.raises(ValueError):
        APISettings(allowed_origins=("*",))


def test_timeout_holds_slot_until_work_really_finishes(public_result):
    entered, release = Event(), Event()
    result = public_response(public_result)
    class SlowService:
        def answer(self, payload):
            entered.set()
            release.wait(timeout=3)
            return result
    with TestClient(app_for(SlowService(), request_timeout=.03, max_concurrent=1)) as client:
        try:
            response = client.post("/api/questions", json={"question": "First?"})
            assert entered.is_set() and response.status_code == 504
            response = client.post("/api/questions", json={"question": "Second?"})
            assert response.status_code == 503 and response.json()["error"]["code"] == "busy"
            assert client.get("/api/health").status_code == 200
        finally:
            release.set()


def test_readiness_precedes_embedding(monkeypatch):
    calls = []
    def unavailable(*args):
        raise RetrievalError("Not indexed")
    monkeypatch.setattr("backend.answering.require_ready", unavailable)
    class NoEmbedder:
        def embed(self, *args):
            calls.append("unexpected")
    with pytest.raises(RetrievalError):
        retrieve_question("Test?", None, ["snapshot"], EmbeddingSpec(), NoEmbedder())
    assert not calls


@pytest.mark.parametrize("mutation", ["unknown-citation", "quote", "unofficial-link", "bad-status"])
def test_response_projection_fails_closed(public_result, mutation):
    if mutation == "unknown-citation":
        public_result["answer"]["claims"][0]["evidence"][0]["id"] = "E999"
    elif mutation == "quote":
        public_result["answer"]["claims"][0]["evidence"][0]["supporting_quote"] = "Private raw text"
    elif mutation == "unofficial-link":
        public_result["sources"][0]["source"]["source_url"] = "https://example.gov.in.evil.example/file"
    else:
        public_result["answer"]["status"] = "insufficient_evidence"
    with pytest.raises(ValidationError):
        public_response(public_result)


def test_missing_configuration_does_not_load_corpus_or_construct_clients(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("backend.api.service.reviewed_collections", lambda: pytest.fail("No setup work"))
    with pytest.raises(ServiceUnavailable):
        AnswerService().answer(QuestionRequest(question="Test?"))


def test_unavailable_topic_never_constructs_paid_clients(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "fixture-only")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-test-key")
    monkeypatch.setattr("backend.api.service.OpenAIEmbedder", lambda *a: pytest.fail("No paid work"))
    with pytest.raises(TopicUnavailable):
        AnswerService().answer(QuestionRequest(question="Test?", topic="criminal"))
    with TestClient(app_for(StubService(TopicUnavailable()))) as client:
        response = client.post("/api/questions", json={"question": "Test?", "topic": "criminal"})
    assert response.status_code == 422 and response.json()["error"]["code"] == "topic_unavailable"


@pytest.mark.integration
@pytest.mark.parametrize("valid_citation", [True, False])
def test_api_through_postgres_and_real_source_span_validator(connection, retrieval_corpus, monkeypatch, valid_citation):
    """Synthetic vectors and provider output; real SQL, orchestration and citation checks."""
    from contextlib import contextmanager
    from backend.generation.openai_provider import OpenAIGenerator, OpenAISettings
    embed_fixture(connection, retrieval_corpus)
    calls = {"embedding": [], "generation": [], "closed": []}

    class FakeEmbedder:
        def __init__(self, key):
            self.client = SimpleNamespace(close=lambda: calls["closed"].append("embedding"))

        def embed(self, texts, spec):
            calls["embedding"].extend(texts)
            return [vector(1)]

    def generate(**payload):
        calls["generation"].append(payload)
        supplied = json.loads(payload["input"][1]["content"])
        passage = supplied["evidence"][0]["passages"][0]["id"]
        answer = {"status": "answered", "claims": [{"text": "A fictional fixture explanation.",
            "evidence": [{"span_id": passage if valid_citation else "unknown:999"}]}],
            "background": [], "clarifying_questions": [], "limitations": [LIMITATION_NOTICES[4]]}
        return SimpleNamespace(status="completed", output_text=json.dumps(answer), model="gpt-6-luna",
                               usage=None, output=[])

    def generator_factory(settings, key):
        generator = OpenAIGenerator(OpenAISettings(), "fake-test-key")
        generator.client.close()
        generator.client = SimpleNamespace(responses=SimpleNamespace(create=generate),
                                           close=lambda: calls["closed"].append("generation"))
        return generator

    @contextmanager
    def test_connection(url):
        yield connection

    monkeypatch.setenv("DATABASE_URL", "test-fixture-only")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-test-key")
    monkeypatch.setattr("backend.api.service.reviewed_collections", lambda: (LegalCollection("consumer", (retrieval_corpus,)),))
    monkeypatch.setattr("backend.api.service.connect_database", test_connection)
    monkeypatch.setattr("backend.api.service.EmbeddingSpec", lambda **kw: TEST_SPEC)
    monkeypatch.setattr("backend.api.service.OpenAIEmbedder", FakeEmbedder)
    monkeypatch.setattr("backend.api.service.OpenAIGenerator", generator_factory)
    payload = {"question": "What does that mean?", "history": [
        {"role": "user", "content": "Explain this fictional definition."},
        {"role": "assistant", "content": "A prior fictional answer with old reference E999."}]}
    with TestClient(app_for(AnswerService())) as client:
        response = client.post("/api/questions", json=payload)
    assert response.status_code == (200 if valid_citation else 502)
    assert len(calls["embedding"]) == len(calls["generation"]) == 1
    assert "definition" in calls["embedding"][0] and "E999" not in calls["embedding"][0]
    assert sorted(calls["closed"]) == ["embedding", "generation"]
    if valid_citation:
        data = response.json()
        assert data["answer"]["claims"][0]["evidence"] == [{"id": "E1"}]
        assert data["sources"][0]["provision"] == "Section 2"
        assert data["sources"][0]["url"] == "https://example.gov.in/act.pdf"
        assert data["sources"][0]["pages"] == [1]
        assert "supporting_quote" not in response.text
