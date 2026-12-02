from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest

from backend.ingestion.chunking import (
    ChunkingError, build_chunks, load_pages, write_jsonl,
)
from backend.ingestion.extraction import PageRecord, Source, clean_text


INPUT_HASH = "a" * 64


def make_pages(*texts: str) -> list[PageRecord]:
    source = Source(
        document_id="test_act", title="Test Act", act_number="1 of 2020",
        jurisdiction="India", source_url="https://example.gov.in/act.pdf",
        source_listing_url="https://example.gov.in/acts", local_filename="act.pdf",
        sha256="b" * 64, acquired_at=None, verified_at="2026-12-02T03:41:30Z",
        version_status="Unverified", effective_date_status="Unverified",
    )
    pages = []
    for number, text in enumerate(texts, 1):
        count = sum(not char.isspace() for char in text)
        status = ("no_machine_readable_text" if count == 0
                  else "sparse_text" if count < 40 else "text_extracted")
        pages.append(PageRecord(number, text, clean_text(text), status, (), source, "test"))
    return pages


def run(pages: list[PageRecord], *, count: int = 2, limit: int = 6000):
    return build_chunks(pages, INPUT_HASH, expected_pages=len(pages),
                        expected_sections=count, soft_limit=limit)


def assert_traceability(pages, sections, chunks):
    def reconstruct(spans):
        return "".join(pages[span.page_number - 1].cleaned_text[span.start_char:span.end_char]
                       for span in spans)

    assert "".join(section.text for section in sections) == "".join(p.cleaned_text for p in pages)
    for section in sections:
        assert reconstruct(section.page_spans) == section.text
        children = [chunk for chunk in chunks if chunk.parent_section_id == section.section_id]
        if section.section_number is None:
            assert children == []
            continue
        assert "".join(chunk.text for chunk in children) == section.text
        cursor = 0
        for chunk in children:
            assert chunk.section_start_char == cursor
            assert section.text[chunk.section_start_char:chunk.section_end_char] == chunk.text
            assert reconstruct(chunk.page_spans) == chunk.text
            assert chunk.source == pages[0].source
            assert chunk.page_records_sha256 == INPUT_HASH
            cursor = chunk.section_end_char
        assert cursor == len(section.text)


def test_cross_page_sections_preamble_and_exact_unicode_offsets():
    pages = make_pages(
        "THE TEST ACT — ₹100\n1. (1) A right applies,\n",
        "except where this exception applies.\n2. The next rule.\n",
    )
    sections, chunks = run(pages)
    assert [section.section_number for section in sections] == [None, 1, 2]
    assert [span.page_number for span in sections[1].page_spans] == [1, 2]
    assert sections[0].record_type == "front_matter"
    assert len(chunks) == 2
    assert not any(chunk.requires_parent_context for chunk in chunks)
    assert_traceability(pages, sections, chunks)


def test_page_boundary_is_detected_even_without_preceding_newline():
    pages = make_pages("1. First rule ends here.", "2. Second rule starts here.")
    sections, chunks = run(pages)
    assert [section.section_number for section in sections] == [1, 2]
    assert_traceability(pages, sections, chunks)


def test_long_subsections_keep_provisos_explanations_and_roman_clauses():
    pages = make_pages(
        "1. (1) A rule applies.\n(a) First clause.\n(i) Nested clause.\n",
        "Provided that an exception applies.\nExplanation.—Keep this qualification.\n"
        "(2) Another rule applies.\nProvided further that this exception also stays.\n"
        "2. A separate section.\n",
    )
    sections, chunks = run(pages, limit=80)
    first = [chunk for chunk in chunks if chunk.section_number == 1]
    assert len(first) == 2
    assert "Provided that" in first[0].text and "Explanation.—" in first[0].text
    assert "(i) Nested" in first[0].text
    assert "Provided further" in first[1].text
    assert all(chunk.requires_parent_context for chunk in first)
    assert "oversized_chunk" in first[0].warnings
    assert_traceability(pages, sections, chunks)


def test_definition_introduction_attaches_to_first_unit_and_units_are_grouped():
    text = "1. In this Act—\n" + "".join(f"({n}) definition {n};\n" for n in range(1, 7))
    pages = make_pages(text)
    sections, chunks = run(pages, count=1, limit=60)
    assert len(chunks) > 1
    assert chunks[0].text.startswith("1. In this Act—\n(1)")
    assert all(len(chunk.text) <= 60 for chunk in chunks)
    assert_traceability(pages, sections, chunks)


@pytest.mark.parametrize("body", [
    "1. (1) The rule refers to sub-sections (1) and\n(2) jointly.\n(2) The actual next rule.\n",
    "1. (1) First.\n(3) Missing second marker.\n",
    "1. A long unnumbered provision that must never be cut mid-sentence.\n",
    "1. (1) Only one unit exists and must stay whole despite its length.\n",
])
def test_ambiguous_or_unavailable_units_stay_whole(body):
    pages = make_pages(body)
    sections, chunks = run(pages, count=1, limit=20)
    assert len(chunks) == 1
    assert chunks[0].text == clean_text(body)
    assert "ambiguous_structural_boundaries" in chunks[0].warnings
    assert "oversized_chunk" in chunks[0].warnings
    assert_traceability(pages, sections, chunks)


@pytest.mark.parametrize("text", [
    "2. Missing first section.\n", "1. First.\n3. Missing second.\n",
    "1. First.\n1. Duplicate.\n2. Second.\n", "1. First section only.\n",
    "1. First.\n2. Second.\n3. Unexpected third.\n", "No sections here.\n",
])
def test_missing_duplicate_or_unexpected_section_starts_fail(text):
    with pytest.raises(ChunkingError, match="complete expected sequence"):
        run(make_pages(text))


@pytest.mark.parametrize("mutation", ["order", "source", "cleaning", "status", "version", "empty"])
def test_invalid_page_records_fail(mutation):
    pages = make_pages("1. First section.\n", "2. Second section.\n")
    if mutation == "order":
        pages[1] = replace(pages[1], page_number=1)
    elif mutation == "source":
        pages[1] = replace(pages[1], source=replace(pages[1].source, sha256="c" * 64))
    elif mutation == "cleaning":
        pages[1] = replace(pages[1], cleaned_text="2. Changed meaning.\n")
    elif mutation == "status":
        pages[1] = replace(pages[1], status="text_extracted")
    elif mutation == "version":
        pages[1] = replace(pages[1], extraction_version="unknown")
    else:
        pages[1] = make_pages("\n")[0]
        pages[1] = replace(pages[1], page_number=2)
    with pytest.raises(ChunkingError):
        run(pages)


def test_missing_final_page_is_rejected():
    with pytest.raises(ChunkingError, match="Expected 2 pages"):
        build_chunks(make_pages("1. Text.\n"), INPUT_HASH, expected_pages=2, expected_sections=1)


@pytest.mark.parametrize("kwargs", [
    {"expected_pages": 0}, {"expected_sections": 0}, {"soft_limit": 0},
    {"soft_limit": True}, {"page_records_sha256": "bad"},
])
def test_invalid_parameters_fail(kwargs):
    args = dict(page_records_sha256=INPUT_HASH, expected_pages=1, expected_sections=1)
    args.update(kwargs)
    with pytest.raises(ChunkingError):
        build_chunks(make_pages("1. A rule.\n"), **args)


def test_ids_are_repeatable_and_sensitive_to_input_provenance(tmp_path: Path):
    pages = make_pages("1. A rule.\n2. Another rule.\n")
    sections, chunks = run(pages)
    assert run(pages) == (sections, chunks)
    other_sections, other_chunks = build_chunks(
        pages, "f" * 64, expected_pages=1, expected_sections=2,
    )
    assert sections[0].section_id != other_sections[0].section_id
    assert chunks[0].chunk_id != other_chunks[0].chunk_id
    output = tmp_path / "chunks.jsonl"
    write_jsonl(chunks, output)
    first = output.read_bytes()
    assert b"\r\n" not in first
    write_jsonl(run(pages)[1], output)
    assert output.read_bytes() == first


@pytest.mark.parametrize("contents", ["", "{", "[]", "{}", "\n"])
def test_malformed_or_empty_input_fails(tmp_path: Path, contents):
    path = tmp_path / "pages.jsonl"
    path.write_text(contents, encoding="utf-8")
    with pytest.raises(ChunkingError):
        pages, checksum = load_pages(path)
        build_chunks(pages, checksum, expected_pages=1, expected_sections=1)


def test_cli_round_trip_and_preserves_outputs_on_bad_input(tmp_path: Path):
    pages = make_pages("1. First section.\n", "2. Second section.\n")
    input_path = tmp_path / "pages.jsonl"
    content = "".join(json.dumps(asdict(page)) + "\n" for page in pages)
    input_path.write_text(content, encoding="utf-8")
    loaded, checksum = load_pages(input_path)
    assert loaded == pages
    assert checksum == sha256(input_path.read_bytes()).hexdigest()
    sections_path, chunks_path = tmp_path / "sections.jsonl", tmp_path / "chunks.jsonl"
    command = [sys.executable, "-m", "scripts.chunk_document", "--pages", str(input_path),
               "--sections", str(sections_path), "--chunks", str(chunks_path),
               "--expected-pages", "2", "--expected-sections", "2"]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert len(chunks_path.read_text(encoding="utf-8").splitlines()) == 2
    previous = sections_path.read_bytes(), chunks_path.read_bytes()
    input_path.write_text("{}", encoding="utf-8")
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 1
    assert (sections_path.read_bytes(), chunks_path.read_bytes()) == previous
    result = subprocess.run(command + ["--chunks", str(input_path)], capture_output=True, text=True)
    assert result.returncode == 2
    assert input_path.read_text(encoding="utf-8") == "{}"
