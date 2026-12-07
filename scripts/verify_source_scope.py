"""Read-only local scope-isolation proof; uses a stored vector, never model APIs."""

import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from backend.generation.answers import make_evidence
from backend.ingestion.awareness import load_awareness_corpora
from backend.retrieval.collections import local_preview_enabled, reviewed_collections, search_collections
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec
from backend.retrieval.search import search_exact


def main():
    if not local_preview_enabled():
        raise ValueError("This proof requires the explicitly enabled local preview")
    archive = next(c for c in load_awareness_corpora() if c.sections[0].source.document_id == "registration_1908")
    collections = reviewed_collections()
    ids = list(dict.fromkeys(c.corpus_id for g in collections for c in g.corpora))
    spec = EmbeddingSpec(model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
    with connect_database(os.environ["DATABASE_URL"]) as connection:
        register_types(connection)
        connection.execute("SET default_transaction_read_only=on")
        counts = connection.execute("""SELECT count(*), count(e.chunk_id) FROM chunks c
            LEFT JOIN embeddings e ON e.chunk_id=c.chunk_id AND e.text_sha256=c.text_sha256
              AND e.provider=%s AND e.model=%s AND e.dimensions=%s WHERE c.corpus_id=%s""",
            (spec.provider, spec.model, spec.dimensions, archive.corpus_id)).fetchone()
        row = connection.execute("""SELECT e.embedding::text FROM embeddings e
            JOIN chunks c ON c.chunk_id=e.chunk_id AND c.text_sha256=e.text_sha256
            WHERE c.corpus_id=%s AND c.record->>'provision_label'='Section 17'
              AND e.provider=%s AND e.model=%s AND e.dimensions=%s LIMIT 1""",
            (archive.corpus_id, spec.provider, spec.model, spec.dimensions)).fetchone()
        if row is None:
            raise ValueError("Expected archived vector is absent; cannot run the isolation proof")
        vector = json.loads(row[0])
        raw = search_exact(connection, [*ids, archive.corpus_id], spec, vector, top_k=1)
        assert raw.matches[0].corpus_id == archive.corpus_id
        class StoredVector:
            def embed(self, texts, requested_spec):
                assert requested_spec == spec
                return [vector]
        allowed = search_collections("Synthetic source-isolation probe", connection, collections, spec, StoredVector())
        assert archive.corpus_id not in allowed.corpus_ids
        assert all(m.corpus_id != archive.corpus_id for m in allowed.matches)
        evidence = make_evidence(allowed)
        assert all(e.source["document_id"] != "registration_1908" for e in evidence)
    with urlopen("http://127.0.0.1:8000/api/coverage", timeout=20) as response:
        coverage = json.load(response)
    request = Request("http://127.0.0.1:8000/api/readiness", headers={"x-nyaya-proxy-key": os.environ.get("API_PROXY_SECRET", "")})
    with urlopen(request, timeout=20) as response:
        readiness = json.load(response)
    assert readiness["ready"] and readiness["documents"] == 36
    assert len(coverage["documents"]) == 36
    assert all(d["document_id"] != "registration_1908" for d in coverage["documents"])
    assert next(t for t in coverage["topics"] if t["id"] == "rental")["document_count"] == 1
    assert coverage["scope_notice"]
    report = {"date": "2026-12-07", "local_only": True,
              "excluded_document_id": "registration_1908", "archived_corpus_id": archive.corpus_id,
              "archived_chunks_preserved": counts[0], "archived_vectors_preserved": counts[1],
              "active_snapshots": len(ids), "active_chunks": sum(len(c.chunks) for c in {c.corpus_id: c for g in collections for c in g.corpora}.values()),
              "read_only_database_probe": True, "raw_search_would_select_excluded_snapshot": True,
              "active_search_and_generation_evidence_exclude_snapshot": True,
              "running_api_coverage_excludes_snapshot": True, "running_api_ready": True,
              "scope_notice": coverage["scope_notice"], "embedding_requests": 0, "generation_requests": 0,
              "limits": ["Scope isolation proof, not semantic answer or current-law validation.",
                         "Archived source metadata and vectors remain unchanged; replacement/reclassification is pending.",
                         "Other source snapshots have not received a comprehensive jurisdiction review."]}
    Path("data/reports/source_scope.verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
