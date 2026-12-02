import json
from types import SimpleNamespace

import pytest

from backend.retrieval.corpus import RetrievalError, load_corpus
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts, validate_vector
from backend.retrieval.evaluation import load_questions, score_ranking
from scripts.configure_local_db import configure


def test_import_validation_and_multiple_source_artifact_identity(corpus_files, retrieval_corpus):
    assert len(retrieval_corpus.chunks) == 3
    assert len({chunk.parent_section_id for chunk in retrieval_corpus.chunks}) == 2
    assert load_corpus(*corpus_files, expected_pages=1, expected_sections=2) == retrieval_corpus


@pytest.mark.parametrize("mutation", ["text", "parent", "provenance", "duplicate", "missing", "span", "id"])
def test_modified_artifacts_are_rejected(corpus_files, mutation):
    chunks_path = corpus_files[2]
    rows = [json.loads(line) for line in chunks_path.read_text(encoding="utf-8").splitlines()]
    if mutation == "text":
        rows[0]["text"] += "changed"
    elif mutation == "parent":
        rows[0]["parent_section_id"] = "unknown"
    elif mutation == "provenance":
        rows[0]["source"]["sha256"] = "f" * 64
    elif mutation == "duplicate":
        rows.append(rows[0])
    elif mutation == "missing":
        rows.pop()
    elif mutation == "span":
        rows[0]["page_spans"][0]["start_char"] += 1
    else:
        rows[0]["chunk_id"] = "fake-id"
    chunks_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    with pytest.raises(RetrievalError, match="differ"):
        load_corpus(*corpus_files, expected_pages=1, expected_sections=2)


def test_missing_artifacts_are_clear(tmp_path):
    with pytest.raises(RetrievalError):
        load_corpus(tmp_path / "pages", tmp_path / "sections", tmp_path / "chunks")


@pytest.mark.parametrize("settings", [{"model": "unknown"}, {"dimensions": 3}, {"dimensions": True}, {"provider": "other"}])
def test_model_configuration_validation(settings):
    with pytest.raises(RetrievalError):
        EmbeddingSpec(**settings)


def test_real_token_preflight_treats_special_token_text_as_data():
    spec = EmbeddingSpec()
    counts = token_counts(["hello world", "<|endoftext|> is source text"], spec)
    assert counts[0] == 2
    assert counts[1] > 0
    with pytest.raises(RetrievalError, match="non-empty"):
        token_counts([" "], spec)
    with pytest.raises(RetrievalError, match="8192"):
        token_counts(["word " * 9000], spec)


@pytest.mark.parametrize("bad", [[], [0.0] * 1536, [float("nan")] * 1536,
                                  [float("inf")] * 1536, [True] * 1536,
                                  ["x"] * 1536, [1e39] * 1536, [1e-50] * 1536])
def test_invalid_vectors_fail(bad):
    with pytest.raises(RetrievalError):
        validate_vector(bad, 1536)


def test_provider_request_maps_exact_input_and_validates_response(monkeypatch):
    requests = []
    def create(**kwargs):
        requests.append(kwargs)
        return SimpleNamespace(model="text-embedding-3-small",
                               data=[SimpleNamespace(index=0, embedding=[1.0] + [0.0] * 1535)])
    constructor = []
    def client(**kwargs):
        constructor.append(kwargs)
        return SimpleNamespace(embeddings=SimpleNamespace(create=create))
    monkeypatch.setattr("backend.retrieval.embeddings.OpenAI", client)
    embedder = OpenAIEmbedder("test-placeholder-not-a-key")
    assert len(embedder.embed(["An original legal passage."], EmbeddingSpec())[0]) == 1536
    assert requests[0]["input"] == ["An original legal passage."]
    assert requests[0]["dimensions"] == 1536
    assert constructor[0]["max_retries"] == 0
    assert constructor[0]["base_url"] == "https://api.openai.com/v1"
    with pytest.raises(RetrievalError):
        embedder.embed(["A test"], EmbeddingSpec(provider="synthetic-test"))
    assert len(requests) == 1


@pytest.mark.parametrize("bad_response", [
    SimpleNamespace(model="other", data=[]),
    SimpleNamespace(model="text-embedding-3-small", data=[SimpleNamespace(index=1, embedding=[1.0]*1536)]),
    SimpleNamespace(model="text-embedding-3-small", data=[SimpleNamespace(index=0, embedding=[1.0])]),
])
def test_provider_response_validation(monkeypatch, bad_response):
    monkeypatch.setattr("backend.retrieval.embeddings.OpenAI",
                        lambda **kwargs: SimpleNamespace(embeddings=SimpleNamespace(create=lambda **kw: bad_response)))
    with pytest.raises(RetrievalError):
        OpenAIEmbedder("test-placeholder").embed(["text"], EmbeddingSpec())


def test_missing_api_key_fails_without_a_request():
    with pytest.raises(RetrievalError, match="OPENAI_API_KEY"):
        OpenAIEmbedder("")


def test_local_db_configuration_preserves_other_settings_and_never_replaces_secrets(tmp_path):
    path = tmp_path / ".env"
    path.write_text("OPENAI_API_KEY=existing-test-placeholder\nPOSTGRES_USER=\n", encoding="utf-8")
    assert configure(path)
    first = path.read_text(encoding="utf-8")
    assert "OPENAI_API_KEY=existing-test-placeholder" in first
    assert "DATABASE_URL=postgresql://nyaya:" in first
    assert not configure(path)
    assert path.read_text(encoding="utf-8") == first
    path.write_text("DATABASE_URL=existing-test-placeholder\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Partial"):
        configure(path)
    assert path.read_text(encoding="utf-8") == "DATABASE_URL=existing-test-placeholder\n"


def test_section_metrics_count_unique_evidence_and_rank_first_hit():
    result = score_ranking({("act-a", 2), ("act-b", 2)},
                           [("act-x", 2), ("act-a", 2), ("act-a", 2)])
    assert result == {"recall_at_k": 0.5, "reciprocal_rank_at_k": 0.5}
    assert score_ranking({("act-a", 2)}, []) == {"recall_at_k": 0.0, "reciprocal_rank_at_k": 0.0}
    with pytest.raises(RetrievalError):
        score_ranking(set(), [])


@pytest.mark.parametrize("contents", ["", "{}", "[]", "{", '{"id":"q1","question":"test"}'])
def test_invalid_evaluation_labels_fail(tmp_path, contents):
    path = tmp_path / "questions.jsonl"
    path.write_text(contents, encoding="utf-8")
    with pytest.raises(RetrievalError):
        load_questions(path)


def test_provisional_question_labels_are_explicit_and_targets_are_document_scoped(tmp_path):
    question = {"id": "q1", "question": "A fictional question", "label_status": "provisional",
                "expected_evidence": [{"document_id": "act-a", "section_number": 2}]}
    path = tmp_path / "questions.jsonl"
    path.write_text(json.dumps(question) + "\n", encoding="utf-8")
    assert load_questions(path) == [question]
    path.write_text((json.dumps(question) + "\n") * 2, encoding="utf-8")
    with pytest.raises(RetrievalError):
        load_questions(path)
