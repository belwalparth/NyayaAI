"""Local preview is explicitly scoped and cannot activate on hosted databases."""

import pytest

from backend.api.contracts import QuestionRequest, public_response
from backend.api.service import coverage
from backend.retrieval.collections import local_preview_enabled, reviewed_collections, select_collections
from backend.retrieval.corpus import RetrievalError


@pytest.mark.parametrize("url,hosted", [
    ("postgresql://example:unused@example.neon.tech/test", None),
    ("postgresql://example:unused@db/test", "RENDER"),
    ("postgresql://example:unused@db/test", "VERCEL"),
])
def test_preview_refuses_hosted_databases_and_deployment_runtimes(monkeypatch, url, hosted):
    monkeypatch.setenv("API_ENABLE_LOCAL_CORPUS", "1")
    monkeypatch.setenv("DATABASE_URL", url)
    if hosted:
        monkeypatch.setenv(hosted, "1")
    with pytest.raises(RetrievalError, match="restricted"):
        local_preview_enabled()


def test_default_coverage_remains_consumer_only(monkeypatch):
    monkeypatch.delenv("API_ENABLE_LOCAL_CORPUS", raising=False)
    info = coverage()
    assert info["local_preview"] is False
    assert info["active_domains"] == ["consumer"]
    assert {t["id"] for t in info["topics"]} == {"consumer", "motor_traffic", "rental", "basic_rights", "criminal"}


def test_local_chat_includes_eligible_pinned_vectors_and_manual_sections(monkeypatch):
    monkeypatch.setenv("API_ENABLE_LOCAL_CORPUS", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://example:unused@db/test")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    selected = reviewed_collections()
    corpora = {c.corpus_id: c for collection in selected for c in collection.corpora}
    assert len(corpora) == 52
    assert sum(len(c.chunks) for c in corpora.values()) == 471
    assert all(p.source.document_id != "registration_1908" for c in corpora.values() for p in c.sections)
    assert select_collections("auto", selected) == selected
    for topic, required, excluded in [
        ("women_safety", "posh_2013", "motor_vehicles_1988_historical"),
        ("cyber_digital", "cyber_dos_donts", "transfer_property_1882"),
        ("criminal", "legal_services_1987", "it_2000"),
    ]:
        assert QuestionRequest(question="Test?", topic=topic).topic == topic
        ids = {c.sections[0].source.document_id for group in select_collections(topic, selected) for c in group.corpora}
        assert required in ids and excluded not in ids
    assert select_collections("basic_rights", selected) == select_collections("criminal", selected)
    info = coverage()
    assert info["local_preview"] and len(info["topics"]) == 6
    assert all(t["available"] for t in info["topics"])
    assert len(info["documents"]) == 52
    assert "nonbinding tenancy model" in info["scope_notice"]
    assert "state-specific review" in info["scope_notice"]
    assert next(t for t in info["topics"] if t["id"] == "rental")["document_count"] == 3


def test_cert_in_sources_render_without_allowing_lookalike_hosts():
    from pydantic import ValidationError
    from backend.api.contracts import PublicSource

    source = dict(id="E1", document_id="test", title="Test", provision="Test", pages=[1],
                  url="https://cert-in.org.in/PDF/Dos_and_Donts.pdf", jurisdiction="India",
                  version_status="Test", effective_date_status="Test", verified_at=None)
    assert PublicSource(**source).url.startswith("https://cert-in.org.in/")
    source["url"] = "https://cert-in.org.in.evil.example/fake.pdf"
    with pytest.raises(ValidationError):
        PublicSource(**source)


@pytest.mark.parametrize("topic", ["auto", "consumer", "women_safety", "cyber_digital", "criminal", "rental", "motor_traffic", "basic_rights"])
def test_service_passes_full_enabled_scope_and_separate_preference(monkeypatch, topic):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from backend.api.service import AnswerService
    monkeypatch.setenv("API_ENABLE_LOCAL_CORPUS", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://example:unused@db/test")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-unused")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    available = reviewed_collections()
    client = SimpleNamespace(client=SimpleNamespace(close=lambda: None))
    monkeypatch.setattr("backend.api.service.OpenAIEmbedder", lambda *args: client)
    monkeypatch.setattr("backend.api.service.OpenAIGenerator", lambda *args: client)
    monkeypatch.setattr("backend.api.service.connect_database", lambda *args: nullcontext(None))
    monkeypatch.setattr("backend.api.service.register_types", lambda *args: None)
    class VerifiedScope(Exception):
        pass
    def search(question, connection, scope, spec, embedder, *, preferred):
        assert scope == available
        assert preferred == (() if topic == "auto" else select_collections(topic, available))
        raise VerifiedScope()
    monkeypatch.setattr("backend.api.service.search_collections", search)
    with pytest.raises(VerifiedScope):
        AnswerService().answer(QuestionRequest(question="Synthetic scope check", topic=topic))
