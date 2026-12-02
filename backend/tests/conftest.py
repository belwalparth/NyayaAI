from pathlib import Path

import pytest

from backend.ingestion.chunking import build_chunks, load_pages, write_jsonl
from backend.ingestion.extraction import PageRecord, Source, write_pages
from backend.retrieval.corpus import load_corpus


@pytest.fixture
def corpus_files(tmp_path: Path):
    source = Source(
        document_id="test_act", title="Test Act", act_number="1 of 2020", jurisdiction="India",
        source_url="https://example.gov.in/act.pdf", source_listing_url="https://example.gov.in/acts",
        local_filename="act.pdf", sha256="b" * 64, acquired_at=None,
        verified_at="2026-12-02T03:41:30Z", version_status="Unverified", effective_date_status="Unverified",
    )
    text = ("Front matter\n1. A complete first section that retains its qualification.\n"
            "2. Definitions for this test only.\n"
            "(1) Goods means the first fictional definition. Provided that its exception stays.\n"
            "(2) Service means the second fictional definition. Explanation.—Keep this explanation.\n")
    page = PageRecord(1, text, text, "text_extracted", (), source, "test")
    pages_path, sections_path, chunks_path = (tmp_path / name for name in ("pages.jsonl", "sections.jsonl", "chunks.jsonl"))
    write_pages([page], pages_path)
    pages, checksum = load_pages(pages_path)
    sections, chunks = build_chunks(pages, checksum, expected_pages=1, expected_sections=2, soft_limit=130)
    write_jsonl(sections, sections_path)
    write_jsonl(chunks, chunks_path)
    return pages_path, sections_path, chunks_path


@pytest.fixture
def retrieval_corpus(corpus_files):
    return load_corpus(*corpus_files, expected_pages=1, expected_sections=2)
