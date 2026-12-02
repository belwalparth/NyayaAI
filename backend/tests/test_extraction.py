from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pymupdf
import pytest

from backend.ingestion.extraction import (
    ExtractionError, Source, clean_text, extract_pages, load_source, write_pages,
)


def source_for(pdf: Path) -> Source:
    return Source(
        document_id="test_act", title="Test Act", act_number="1 of 2020",
        jurisdiction="India", source_url="https://example.gov.in/test.pdf",
        source_listing_url="https://example.gov.in/acts", local_filename=pdf.name,
        sha256=sha256(pdf.read_bytes()).hexdigest(), acquired_at=None,
        verified_at="2026-12-02T03:41:30Z", version_status="Unverified test fixture",
        effective_date_status="Unverified",
    )


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    path = tmp_path / "test.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 72), "1. A consumer shall not lose rights; except as provided.\n(2) Keep this exception.")
        document.new_page()  # Deliberately blank.
        page = document.new_page()
        # Raster-only page, distinct from the blank page.
        image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 10, 10), False)
        image.clear_with(100)
        page.insert_image(pymupdf.Rect(72, 72, 172, 172), pixmap=image)
        page = document.new_page()
        page.insert_text((72, 72), "4")  # Header-only / sparse page.
        document.save(path)
    return path


def test_cleaning_preserves_legal_characters_and_line_structure():
    raw = "  2. (1) shall NOT—except:  \t\r\n(a) inter-\rvene; ₹100\u00a0\r\n\r\n"
    expected = "  2. (1) shall NOT—except:\n(a) inter-\nvene; ₹100\u00a0\n\n"
    assert clean_text(raw) == expected
    assert clean_text(expected) == expected


def test_page_order_missing_text_and_sparse_detection(pdf: Path):
    source = source_for(pdf)
    records = extract_pages(pdf, source)
    assert [record.page_number for record in records] == [1, 2, 3, 4]
    assert [record.status for record in records] == [
        "text_extracted", "no_machine_readable_text", "no_machine_readable_text", "sparse_text",
    ]
    assert records[0].warnings == ()
    assert all(record.warnings for record in records[1:])
    assert all(record.source == source for record in records)
    assert all(record.pymupdf_version == pymupdf.VersionBind for record in records)
    with pymupdf.open(pdf) as document:
        assert records[0].raw_text == document[0].get_text("text", sort=False)
    assert "shall not" in records[0].cleaned_text
    assert "(2) Keep this exception." in records[0].cleaned_text


def test_round_trip_and_repeatable_output(pdf: Path, tmp_path: Path):
    source = source_for(pdf)
    manifest = tmp_path / "source.json"
    manifest.write_text(json.dumps(asdict(source)), encoding="utf-8")
    assert load_source(manifest) == source
    output = tmp_path / "processed" / "pages.jsonl"
    write_pages(extract_pages(pdf, source), output)
    first = output.read_bytes()
    rows = [json.loads(line) for line in first.decode("utf-8").splitlines()]
    assert len(rows) == 4
    assert rows[0]["source"] == asdict(source)
    assert rows[0]["page_number"] == 1
    assert rows[1]["raw_text"] == ""
    write_pages(extract_pages(pdf, source), output)
    assert output.read_bytes() == first


@pytest.mark.parametrize("updates", [
    {"document_id": ""}, {"title": 123}, {"sha256": "bad"},
    {"source_url": "http://example.gov.in/test.pdf"}, {"source_listing_url": "relative/path"},
    {"verified_at": "yesterday"}, {"verified_at": "2026-12-02T00:00:00"},
    {"acquired_at": False}, {"effective_date_status": ""},
])
def test_invalid_source_fields(pdf: Path, updates: dict):
    with pytest.raises(ExtractionError):
        replace(source_for(pdf), **updates)


@pytest.mark.parametrize("contents", ["{", "[]", "{}", '{"extra": true}'])
def test_invalid_manifest(tmp_path: Path, contents: str):
    path = tmp_path / "source.json"
    path.write_text(contents, encoding="utf-8")
    with pytest.raises(ExtractionError):
        load_source(path)


def test_missing_manifest(tmp_path: Path):
    with pytest.raises(ExtractionError, match="Cannot load source"):
        load_source(tmp_path / "missing.json")


def test_checksum_mismatch(pdf: Path):
    with pytest.raises(ExtractionError, match="checksum"):
        extract_pages(pdf, replace(source_for(pdf), sha256="0" * 64))


def test_missing_pdf(pdf: Path, tmp_path: Path):
    with pytest.raises(ExtractionError, match="Cannot read PDF"):
        extract_pages(tmp_path / "missing.pdf", source_for(pdf))


def test_corrupt_pdf(tmp_path: Path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"This is not a PDF")
    with pytest.raises(ExtractionError, match="Cannot extract PDF"):
        extract_pages(path, source_for(path))


def test_encrypted_pdf(tmp_path: Path):
    path = tmp_path / "locked.pdf"
    with pymupdf.open() as document:
        document.new_page()
        document.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                      owner_pw="owner-test", user_pw="reader-test")
    with pytest.raises(ExtractionError, match="Encrypted"):
        extract_pages(path, source_for(path))


def test_cli_preserves_input_and_existing_output_on_bad_source(pdf: Path, tmp_path: Path):
    manifest = tmp_path / "source.json"
    manifest.write_text(json.dumps(asdict(replace(source_for(pdf), sha256="0" * 64))),
                        encoding="utf-8")
    output = tmp_path / "pages.jsonl"
    output.write_text("existing output", encoding="utf-8")
    result = subprocess.run([
        sys.executable, "-m", "scripts.extract_document", "--pdf", str(pdf),
        "--source", str(manifest), "--output", str(output),
    ], capture_output=True, text=True)
    assert result.returncode == 1
    assert "checksum" in result.stderr
    assert output.read_text(encoding="utf-8") == "existing output"
    original = pdf.read_bytes()
    result = subprocess.run([
        sys.executable, "-m", "scripts.extract_document", "--pdf", str(pdf),
        "--source", str(manifest), "--output", str(pdf),
    ], capture_output=True, text=True)
    assert result.returncode == 2
    assert pdf.read_bytes() == original
