"""Validate corpus-first source excerpts and write an offline embedding preflight."""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path

from backend.ingestion.awareness import MANIFEST, load_awareness_corpora
from backend.retrieval.corpus import RetrievalError
from backend.retrieval.embeddings import EmbeddingSpec, token_counts


def preflight(manifest: Path = MANIFEST) -> dict:
    corpora = load_awareness_corpora(manifest)
    spec = EmbeddingSpec()
    documents = []
    for corpus in corpora:
        counts = token_counts([chunk.text for chunk in corpus.chunks], spec)
        source = corpus.sections[0].source
        documents.append({"document_id": source.document_id, "corpus_id": corpus.corpus_id,
            "source_url": source.source_url, "sha256": source.sha256,
            "units": len(counts), "input_tokens": sum(counts), "max_chunk_tokens": max(counts),
            "provisions": [p.provision_label for p in corpus.sections],
            "version_status": source.version_status, "effective_date_status": source.effective_date_status})
    return {"recorded_at_utc": datetime.now(timezone.utc).isoformat(), "model": asdict(spec),
        "documents": documents, "total_documents": len(documents),
        "total_units": sum(d["units"] for d in documents),
        "input_tokens": sum(d["input_tokens"] for d in documents),
        "paid_api_calls": False, "database_imported": False,
        "answer_activation_approved": False,
        "limitations": ["Exact official source snapshots, not a current-law consolidation.",
                        "Provision currency, linked exceptions and transition review remain required before public answers.",
                        "Existing Consumer corpus and runtime collection registrations are unchanged."]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = preflight(args.manifest)
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        print(json.dumps(report, indent=2))
    except (RetrievalError, OSError) as exc:
        parser.exit(1, f"Awareness preparation failed: {exc}\n")


if __name__ == "__main__":
    main()
