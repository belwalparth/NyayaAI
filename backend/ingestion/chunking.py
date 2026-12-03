"""Lossless, conservative section/structural chunking for curated page records.

This validates numbering, not legal independence. Parent sections remain required
context when a long section is split. Headers and marginal text are not removed.
"""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Literal

from backend.ingestion.extraction import PageRecord, Source, clean_text


CHUNKING_VERSION = "1"
SECTION_START = re.compile(r"(?m)^([1-9][0-9]*)\.[ \t]+(?=\S)")
UNIT_START = re.compile(r"(?m)^\(([1-9][0-9]*)\)[ \t]+(?=\S)")


class ChunkingError(ValueError):
    """Input coverage or structural numbering cannot safely be established."""


@dataclass(frozen=True)
class PageSpan:
    page_number: int
    start_char: int  # Inclusive Python character offset in this page's cleaned_text.
    end_char: int  # Exclusive; not a byte offset or PDF coordinate.


@dataclass(frozen=True)
class SectionRecord:
    section_id: str
    record_type: Literal["section", "front_matter"]
    section_number: int | None
    document_start_char: int
    document_end_char: int
    text: str
    page_spans: tuple[PageSpan, ...]
    source: Source
    page_records_sha256: str
    warnings: tuple[str, ...]
    chunking_version: str = CHUNKING_VERSION


@dataclass(frozen=True)
class ChunkRecord:
    chunk_id: str
    parent_section_id: str
    section_number: int | None
    chunk_index: int
    section_start_char: int
    section_end_char: int
    text: str
    page_spans: tuple[PageSpan, ...]
    source: Source
    page_records_sha256: str
    soft_limit: int
    requires_parent_context: bool
    warnings: tuple[str, ...]
    chunking_version: str = CHUNKING_VERSION


def load_pages(path: Path) -> tuple[list[PageRecord], str]:
    """Load strict page records and hash the exact input artifact for traceability."""
    try:
        contents = path.read_bytes()
        pages = []
        for line_number, line in enumerate(contents.decode("utf-8").splitlines(), 1):
            data = json.loads(line)
            if not isinstance(data, dict):
                raise ChunkingError(f"Page record {line_number} must be a JSON object.")
            data["source"] = Source(**data["source"])
            if not isinstance(data["warnings"], list):
                raise ChunkingError(f"Page record {line_number} warnings must be an array.")
            data["warnings"] = tuple(data["warnings"])
            pages.append(PageRecord(**data))
        return pages, sha256(contents).hexdigest()
    except (OSError, UnicodeError, ValueError, TypeError, KeyError) as exc:
        raise ChunkingError(f"Cannot load page records from {path}: {exc}") from exc


def validate_pages(pages: list[PageRecord], expected_pages: int) -> None:
    if type(expected_pages) is not int or expected_pages < 1:
        raise ChunkingError("Expected page count must be a positive integer.")
    if len(pages) != expected_pages:
        raise ChunkingError(f"Expected {expected_pages} pages, received {len(pages)}.")
    first = pages[0]
    for number, page in enumerate(pages, 1):
        if type(page.page_number) is not int or page.page_number != number:
            raise ChunkingError("Pages must occur exactly once, in order, starting at 1.")
        if page.source != first.source:
            raise ChunkingError("Mixed source provenance in page records.")
        if not isinstance(page.raw_text, str) or not isinstance(page.cleaned_text, str):
            raise ChunkingError(f"Page {number} text fields must be strings.")
        if page.cleaned_text != clean_text(page.raw_text):
            raise ChunkingError(f"Page {number} cleaned text differs from the approved cleaning policy.")
        if (not isinstance(page.pymupdf_version, str) or not page.pymupdf_version
                or page.extraction_version != "1"
                or page.pymupdf_version != first.pymupdf_version):
            raise ChunkingError("Mixed or unsupported extraction versions.")
        if (not isinstance(page.warnings, tuple)
                or any(not isinstance(item, str) for item in page.warnings)):
            raise ChunkingError(f"Invalid warnings on page {number}.")
        count = sum(not char.isspace() for char in page.cleaned_text)
        expected_status = ("no_machine_readable_text" if count == 0
                           else "sparse_text" if count < 40 else "text_extracted")
        if page.status != expected_status:
            raise ChunkingError(f"Page {number} status is inconsistent with its text.")
        if page.status == "no_machine_readable_text":
            raise ChunkingError(f"Page {number} has no machine-readable text; inspect before chunking.")


def page_spans(start: int, end: int, ranges: list[tuple[int, int, int]]) -> tuple[PageSpan, ...]:
    return tuple(PageSpan(number, max(start, left) - left, min(end, right) - left)
                 for number, left, right in ranges if max(start, left) < min(end, right))


def stable_id(*parts: str) -> str:
    return sha256(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


def structural_ranges(text: str, soft_limit: int) -> tuple[list[tuple[int, int]], tuple[str, ...]]:
    """Group complete numbered units; fall back to the whole section on ambiguity."""
    if len(text) <= soft_limit:
        return [(0, len(text))], ()
    units = [(match.start(), int(match.group(1))) for match in UNIT_START.finditer(text)]
    inline_first = re.match(r"[1-9][0-9]*\.[ \t]+\((1)\)[ \t]+", text)
    if inline_first:
        units.insert(0, (0, 1))
    numbers = [number for _, number in units]
    if len(numbers) < 2 or numbers != list(range(1, len(numbers) + 1)):
        return [(0, len(text))], ("ambiguous_structural_boundaries", "oversized_unsplit_section")
    # Attach the section introduction to its first unit. Provisos, explanations,
    # alphabetic/roman clauses stay inside that unit, including across pages.
    starts = [0] + [start for start, _ in units[1:]] + [len(text)]
    grouped = []
    group_start = starts[0]
    for left, right in zip(starts, starts[1:]):
        if right - group_start > soft_limit and left > group_start:
            grouped.append((group_start, left))
            group_start = left
    grouped.append((group_start, len(text)))
    return grouped, ("structural_split_requires_review",)


def build_chunks(
    pages: list[PageRecord], page_records_sha256: str, *, expected_pages: int,
    expected_sections: int, soft_limit: int = 6000,
) -> tuple[list[SectionRecord], list[ChunkRecord]]:
    validate_pages(pages, expected_pages)
    if type(expected_sections) is not int or expected_sections < 1:
        raise ChunkingError("Expected section count must be a positive integer.")
    if type(soft_limit) is not int or soft_limit < 1:
        raise ChunkingError("Soft limit must be a positive integer.")
    if not re.fullmatch(r"[0-9a-f]{64}", page_records_sha256):
        raise ChunkingError("Input page-record checksum must be SHA-256.")
    source = pages[0].source
    stream = "".join(page.cleaned_text for page in pages)
    ranges = []
    boundaries = []
    cursor = 0
    for page in pages:
        ranges.append((page.page_number, cursor, cursor + len(page.cleaned_text)))
        boundaries.extend((cursor + match.start(), int(match.group(1)))
                          for match in SECTION_START.finditer(page.cleaned_text))
        cursor += len(page.cleaned_text)
    if [number for _, number in boundaries] != list(range(1, expected_sections + 1)):
        raise ChunkingError("Section starts must match the complete expected sequence; inspect candidates.")
    starts: list[tuple[int, int | None]] = list(boundaries)
    if starts[0][0] > 0:
        starts.insert(0, (0, None))
    sections = []
    chunks = []
    for index, (start, number) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else len(stream)
        text = stream[start:end]
        kind = "front_matter" if number is None else "section"
        section_id = stable_id(CHUNKING_VERSION, source.sha256, source.document_id,
                               page_records_sha256, str(number), text)
        warnings = ["layout_artifacts_retained", "legal_boundaries_not_independently_verified"]
        spans = page_spans(start, end, ranges)
        if any(pages[span.page_number - 1].warnings
               or pages[span.page_number - 1].status != "text_extracted" for span in spans):
            warnings.append("source_page_requires_review")
        if number is None:
            sections.append(SectionRecord(section_id, kind, number, start, end, text,
                                          spans, source, page_records_sha256, tuple(warnings)))
            continue
        parts, boundary_warnings = structural_ranges(text, soft_limit)
        warnings.extend(boundary_warnings)
        sections.append(SectionRecord(section_id, kind, number, start, end, text,
                                      spans, source, page_records_sha256, tuple(warnings)))
        for chunk_index, (left, right) in enumerate(parts, 1):
            chunk_warnings = list(warnings)
            if right - left > soft_limit:
                chunk_warnings.append("oversized_chunk")
            chunks.append(ChunkRecord(
                stable_id(section_id, str(left), str(right), text[left:right]), section_id,
                number, chunk_index, left, right, text[left:right],
                page_spans(start + left, start + right, ranges), source, page_records_sha256,
                soft_limit, len(parts) > 1, tuple(chunk_warnings),
            ))
        if "".join(text[left:right] for left, right in parts) != text:
            raise ChunkingError("Internal chunk coverage mismatch.")
    if "".join(section.text for section in sections) != stream:
        raise ChunkingError("Internal document coverage mismatch.")
    return sections, chunks


def write_jsonl(records: list[SectionRecord] | list[ChunkRecord], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Explicit LF gives identical serialization on Windows and Linux.
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for record in records:
            output.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")
