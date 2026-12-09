import json

import pytest

from backend.retrieval import collections
from backend.retrieval.corpus import RetrievalError


def test_default_stays_consumer_only(monkeypatch):
    monkeypatch.delenv("API_CORPUS_RELEASE", raising=False)
    monkeypatch.setenv("API_ENABLE_LOCAL_CORPUS", "0")
    assert not collections.expanded_coverage_enabled()
    assert [g.topic for g in collections.reviewed_collections()] == ["consumer"]


@pytest.mark.parametrize("release", ["unknown", collections.PRODUCTION_RELEASE])
def test_release_requires_known_name_and_bundle(monkeypatch, tmp_path, release):
    monkeypatch.setenv("API_CORPUS_RELEASE", release)
    monkeypatch.setattr(collections, "RELEASE_PATH", tmp_path / "missing.json")
    with pytest.raises(RetrievalError):
        collections.production_release_enabled()


def test_release_checks_loaded_identity_and_counts(monkeypatch, tmp_path):
    groups = collections._local_collections()
    corpora = {c.corpus_id: c for g in groups for c in g.corpora}
    manifest = {"release": collections.PRODUCTION_RELEASE, "corpus_ids": sorted(corpora), "chunks": 471}
    path = tmp_path / "release.json"
    path.write_text(json.dumps(manifest))
    monkeypatch.setattr(collections, "RELEASE_PATH", path)
    monkeypatch.setenv("API_CORPUS_RELEASE", collections.PRODUCTION_RELEASE)
    monkeypatch.setenv("API_ENABLE_LOCAL_CORPUS", "0")
    monkeypatch.setenv("RENDER", "true")
    assert collections.reviewed_collections() == groups
    manifest["corpus_ids"][0] = "wrong-identity"
    path.write_text(json.dumps(manifest))
    with pytest.raises(RetrievalError, match="Loaded sources"):
        collections.reviewed_collections()


def test_local_preview_still_refuses_hosted_runtime(monkeypatch):
    monkeypatch.setenv("API_ENABLE_LOCAL_CORPUS", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(RetrievalError, match="restricted"):
        collections.local_preview_enabled()
