"""Pinned Motor PDF boundaries and amendment cross-references for review only.

These records cannot be loaded as a retrieval Corpus. They retain layout text,
do not consolidate amendments, and make no claim about commencement/current law.
"""

from dataclasses import dataclass
import re
from typing import Literal

from backend.ingestion.chunking import ChunkingError, PageSpan, page_spans, stable_id, validate_pages
from backend.ingestion.extraction import PageRecord


VERSION = "motor-review-1"
EXTRA_LABELS = {2: ("2A",), 163: ("163A", "163B"), 182: ("182A",),
                192: ("192A",), 217: ("217A",)}
BASE_LABELS = tuple(label for n in range(1, 218)
                    for label in (str(n), *EXTRA_LABELS.get(n, ())))
AMENDMENT_LABELS = tuple(str(n) for n in range(1, 94))
# Explicitly checked against the replacement text, not inferred from marginal labels.
NEW_LABELS = {
    "3": ("2B",), "12": ("25A",), "25": ("62A", "62B"),
    "30": ("66A", "66B"), "34": ("88A",), "40": ("110A", "110B"),
    "45": ("134A",), "47": ("136A",), "51": ("164A", "164B"),
    "59": ("177A",), "65": ("182A", "182B"), "76": ("192B",),
    "79": ("194A", "194B", "194C", "194D", "194E", "194F"),
    "84": ("198A",), "85": ("199A", "199B"),
    "89": ("210A", "210B", "210C", "210D"), "90": ("211A",),
    "92": ("215A", "215B", "215C", "215D"),
}


@dataclass(frozen=True)
class Boundary:
    label: str
    page: int
    offset: int
    anchor: str


@dataclass(frozen=True)
class MotorUnit:
    unit_id: str
    kind: Literal["section", "front_matter", "back_matter"]
    provision_label: str | None
    document_start_char: int
    document_end_char: int
    text: str
    page_spans: tuple[PageSpan, ...]
    source_document_id: str
    source_sha256: str
    page_records_sha256: str
    warnings: tuple[str, ...]
    approved_for_retrieval: bool = False


@dataclass(frozen=True)
class AmendmentLink:
    amendment_section: str
    amendment_unit_id: str
    operation: str
    target_kind: Literal["section", "chapter", "schedule", "amending_act"]
    targets: tuple[str, ...]
    new_labels: tuple[str, ...]
    instruction_excerpt: str
    effective_from: None = None
    approved_for_retrieval: bool = False


def build_motor_units(
    pages: list[PageRecord], page_hash: str, *, expected_pages: int,
    source_sha256: str, boundaries: tuple[Boundary, ...],
    expected_labels: tuple[str, ...], end_page: int, end_offset: int,
) -> tuple[MotorUnit, ...]:
    """Slice a pinned, explicitly reviewed boundary profile; never guess on changes."""
    validate_pages(pages, expected_pages)
    if pages[0].source.sha256 != source_sha256 or not re.fullmatch(r"[0-9a-f]{64}", page_hash):
        raise ChunkingError("Motor source identity/hash differs from the boundary profile.")
    if not boundaries or tuple(b.label for b in boundaries) != expected_labels:
        raise ChunkingError("Motor labels must match the complete expected profile.")
    ranges = []
    cursor = 0
    for page in pages:
        ranges.append((page.page_number, cursor, cursor + len(page.cleaned_text)))
        cursor += len(page.cleaned_text)
    stream = "".join(p.cleaned_text for p in pages)

    def position(page: int, offset: int, *, endpoint: bool = False) -> int:
        if type(page) is not int or type(offset) is not int or not 1 <= page <= len(pages):
            raise ChunkingError("Invalid Motor boundary page/offset.")
        length = len(pages[page - 1].cleaned_text)
        if not 0 <= offset <= length or (offset == length and not endpoint):
            raise ChunkingError("Motor boundary offset outside its page.")
        return ranges[page - 1][1] + offset

    starts = []
    for b in boundaries:
        start = position(b.page, b.offset)
        text = pages[b.page - 1].cleaned_text
        if (not isinstance(b.anchor, str) or len(b.anchor) < 12
                or not text.startswith(b.anchor, b.offset)
                or (b.offset > 0 and text[b.offset - 1] != "\n")
                or not re.match(r"(?:\d+\[)?" + re.escape(b.label) + r"\.\s", b.anchor)):
            raise ChunkingError(f"Motor boundary anchor changed for {b.label}.")
        starts.append(start)
    end = position(end_page, end_offset, endpoint=True)
    if any(a >= b for a, b in zip(starts, starts[1:] + [end])):
        raise ChunkingError("Motor boundaries must be strictly ordered and nonempty.")
    pieces: list[tuple[str, str | None, int, int]] = []
    if starts[0]:
        pieces.append(("front_matter", None, 0, starts[0]))
    pieces.extend(("section", b.label, start, stop)
                  for b, start, stop in zip(boundaries, starts, starts[1:] + [end]))
    if end < len(stream):
        pieces.append(("back_matter", None, end, len(stream)))
    units = []
    for kind, label, left, right in pieces:
        text = stream[left:right]
        spans = page_spans(left, right, ranges)
        warnings = ["review_only_not_current_law", "layout_and_footnotes_retained",
                    "legal_boundaries_require_human_review"]
        if any(pages[s.page_number - 1].warnings
               or pages[s.page_number - 1].status != "text_extracted" for s in spans):
            warnings.append("source_page_requires_visual_review")
        units.append(MotorUnit(
            stable_id(VERSION, source_sha256, page_hash, kind, str(label), str(left), str(right), text),
            kind, label, left, right, text, spans, pages[0].source.document_id,
            source_sha256, page_hash, tuple(warnings),
        ))
    if "".join(u.text for u in units) != stream:
        raise ChunkingError("Motor document text coverage mismatch.")
    return tuple(units)


def amendment_links(units: tuple[MotorUnit, ...]) -> tuple[AmendmentLink, ...]:
    """Map 2019 instructions to the principal Act; never apply or date them."""
    sections = [u for u in units if u.kind == "section"]
    if tuple(u.provision_label for u in sections) != AMENDMENT_LABELS:
        raise ChunkingError("Expected all 93 amendment sections, in order.")
    links = []
    for unit in sections:
        label = unit.provision_label
        opening = re.sub(r"\s+", " ", unit.text[:650])
        kind = "section"
        if label == "1":
            operation, kind, targets = "commencement", "amending_act", ("1",)
        elif label == "50" and "Chapter X in the principal Act shall be omitted" in opening:
            operation, kind, targets = "omit", "chapter", ("X",)
        elif label == "51" and "For Chapter XI of the principal Act" in opening:
            operation, kind, targets = "substitute", "chapter", ("XI",)
        elif label == "93" and "Second Schedule shall be omitted" in opening:
            operation, kind, targets = "omit", "schedule", ("Second Schedule",)
        else:
            match = re.search(r"\b(In|in|After|For|Section) section ([1-9][0-9]*[A-Z]?)\b", opening)
            if not match:
                match = re.search(r"\b(Section) ([1-9][0-9]*[A-Z]?)(?=of|\b)", opening)
            if not match:
                raise ChunkingError(f"Unrecognised amendment instruction {label}.")
            verb, target = match.groups()
            operation = {"In": "amend", "in": "amend", "After": "insert_after",
                         "For": "substitute", "Section": "omit"}[verb]
            targets = (target,)
            if target not in BASE_LABELS:
                raise ChunkingError(f"Unknown principal-Act target {target}.")
        new = NEW_LABELS.get(label, ())
        for new_label in new:
            if not re.search(r"(?m)^[\s\"'\u201c\u2018]*" + re.escape(new_label) + r"\.", unit.text):
                raise ChunkingError(f"Replacement label {new_label} absent in amendment {label}.")
        links.append(AmendmentLink(label, unit.unit_id, operation, kind, targets, new,
                                   opening[:350]))
    return tuple(links)
