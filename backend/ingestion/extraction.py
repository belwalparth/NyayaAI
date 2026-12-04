"""Extract evidence without interpreting or reconstructing legal provisions."""

from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Literal
from urllib.parse import urlparse

import pymupdf


class ExtractionError(ValueError):
    """Invalid provenance or a PDF that cannot safely be extracted."""


@dataclass(frozen=True)
class Source:
    document_id: str
    title: str
    act_number: str
    jurisdiction: str
    source_url: str
    source_listing_url: str
    local_filename: str
    sha256: str
    acquired_at: str | None
    verified_at: str
    version_status: str
    effective_date_status: str

    def __post_init__(self) -> None:
        for key, value in asdict(self).items():
            if key == "acquired_at" and value is None:
                continue
            if not isinstance(value, str) or not value.strip():
                raise ExtractionError(f"Source field {key} must be a non-empty string.")
        if not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise ExtractionError("Source sha256 must contain 64 lowercase hexadecimal digits.")
        for url in (self.source_url, self.source_listing_url):
            parsed = urlparse(url)
            if parsed.scheme != "https" or not parsed.hostname:
                raise ExtractionError("Source URLs must be absolute HTTPS URLs.")
        for value in (self.acquired_at, self.verified_at):
            if value is None:
                continue
            try:
                timestamp = datetime.fromisoformat(value)
            except ValueError as exc:
                raise ExtractionError("Source timestamps must be ISO 8601.") from exc
            if timestamp.tzinfo is None:
                raise ExtractionError("Source timestamps must include a timezone.")


@dataclass(frozen=True)
class PageRecord:
    page_number: int  # One-based physical PDF index, not an inferred printed label.
    raw_text: str
    cleaned_text: str
    status: Literal["text_extracted", "sparse_text", "no_machine_readable_text"]
    warnings: tuple[str, ...]
    source: Source
    pymupdf_version: str
    extraction_version: str = "1"


def load_source(path: Path) -> Source:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ExtractionError("Source manifest must be a JSON object.")
        return Source(**data)
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError) as exc:
        raise ExtractionError(f"Cannot load source manifest {path}: {exc}") from exc


def clean_text(text: str) -> str:
    """Normalize newlines and trailing ASCII spaces/tabs; retain everything else."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip(" \t") for line in normalized.split("\n"))


def extract_pages(pdf_path: Path, source: Source) -> list[PageRecord]:
    try:
        pdf_bytes = pdf_path.read_bytes()
    except OSError as exc:
        raise ExtractionError(f"Cannot read PDF {pdf_path}: {exc}") from exc
    if sha256(pdf_bytes).hexdigest() != source.sha256:
        raise ExtractionError("PDF checksum differs from the verified source manifest.")
    records = []
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            if document.needs_pass:
                raise ExtractionError("Encrypted PDFs are unsupported; provide an unlocked official PDF.")
            if document.page_count == 0:
                raise ExtractionError("PDF has no pages.")
            for number, page in enumerate(document, start=1):
                # Preserve PDF content order. Sorting can interleave legal text and marginal notes.
                raw = page.get_text("text", sort=False)
                cleaned = clean_text(raw)
                visible_count = sum(not character.isspace() for character in cleaned)
                warnings = []
                if visible_count == 0:
                    status = "no_machine_readable_text"
                    warnings.append("Blank or image-only page; inspect visually. OCR was not run.")
                elif visible_count < 40:
                    status = "sparse_text"
                    warnings.append("Fewer than 40 non-whitespace characters; inspect for partial extraction.")
                else:
                    status = "text_extracted"
                if "\ufffd" in raw:
                    warnings.append("Unicode replacement character detected; inspect font encoding.")
                records.append(PageRecord(number, raw, cleaned, status, tuple(warnings), source,
                                          pymupdf.VersionBind))
    except (RuntimeError, pymupdf.FileDataError) as exc:
        raise ExtractionError(f"Cannot extract PDF {pdf_path}: {exc}") from exc
    return records


def write_pages(records: list[PageRecord], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "".join(json.dumps(asdict(record), ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8", newline="\n",
    )
