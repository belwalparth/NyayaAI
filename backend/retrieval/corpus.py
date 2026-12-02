"""Validate persisted artifacts against the deterministic M1 pipeline before import."""

from dataclasses import asdict, dataclass
import json
from pathlib import Path

from backend.ingestion.chunking import (
    CHUNKING_VERSION, ChunkRecord, SectionRecord, build_chunks, load_pages, stable_id,
)


class RetrievalError(ValueError):
    """A retrieval input or stored corpus is incomplete or inconsistent."""


@dataclass(frozen=True)
class Corpus:
    corpus_id: str
    sections: tuple[SectionRecord, ...]
    chunks: tuple[ChunkRecord, ...]


def load_corpus(pages_path: Path, sections_path: Path, chunks_path: Path, *,
                expected_pages: int = 40, expected_sections: int = 107) -> Corpus:
    try:
        pages, checksum = load_pages(pages_path)
        saved_sections = [json.loads(line) for line in sections_path.read_text(encoding="utf-8").splitlines()]
        saved_chunks = [json.loads(line) for line in chunks_path.read_text(encoding="utf-8").splitlines()]
        if not saved_chunks or not isinstance(saved_chunks[0], dict):
            raise RetrievalError("Chunk artifact must contain records.")
        soft_limit = saved_chunks[0]["soft_limit"]
        sections, chunks = build_chunks(pages, checksum, expected_pages=expected_pages,
                                        expected_sections=expected_sections, soft_limit=soft_limit)
        # JSON normalizes dataclass tuples to arrays. Compare every field, including
        # IDs, offsets, warnings, parent links and provenance, rather than trusting IDs.
        canonical_sections = json.loads(json.dumps([asdict(section) for section in sections]))
        canonical_chunks = json.loads(json.dumps([asdict(chunk) for chunk in chunks]))
        if saved_sections != canonical_sections or saved_chunks != canonical_chunks:
            raise RetrievalError("Saved sections/chunks differ from the source-page reconstruction; regenerate them.")
        corpus_id = stable_id(pages[0].source.sha256, checksum, CHUNKING_VERSION, str(soft_limit))
        return Corpus(corpus_id, tuple(sections), tuple(chunks))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        if isinstance(exc, RetrievalError):
            raise
        raise RetrievalError("Cannot validate corpus artifacts; check input files and M1 validation errors.") from exc
