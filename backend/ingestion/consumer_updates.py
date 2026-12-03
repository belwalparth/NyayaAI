"""Curated exact-source excerpts for short Consumer Act supporting instruments."""

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import json
from pathlib import Path

from backend.ingestion.chunking import ChunkRecord, PageSpan, SectionRecord, stable_id
from backend.ingestion.extraction import Source, clean_text, extract_pages
from backend.retrieval.corpus import Corpus, RetrievalError


MANIFEST = Path("data/raw/consumer_updates/manifest.json")
VERSION = "consumer-updates-1"


@dataclass(frozen=True)
class SupportingSection(SectionRecord):
    provision_label: str = ""
    applies_to: tuple[int, ...] = ()
    effective_from: str = ""


@dataclass(frozen=True)
class SupportingChunk(ChunkRecord):
    provision_label: str = ""


def _raw_path(name: str) -> Path:
    root = Path("data/raw/consumer_updates").resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise RetrievalError("Consumer update file must stay inside its source directory.")
    return path


def load_consumer_updates(path: Path = MANIFEST) -> tuple[Corpus, ...]:
    """Reconstruct selected legal units from checksum-pinned PDFs and exact offsets."""
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest["version"] != VERSION:
        raise RetrievalError("Unsupported Consumer update manifest version.")
    corpora = []
    for entry in manifest["documents"]:
        source = Source(**entry["source"])
        pages = extract_pages(_raw_path(source.local_filename), source)
        if len(pages) != entry["expected_pages"]:
            raise RetrievalError("Consumer update page count changed.")
        transcription = entry.get("transcription")
        if transcription:
            text = _raw_path(transcription["file"]).read_text(encoding="utf-8")
            if sha256(text.encode()).hexdigest() != transcription["sha256"] or len(pages) != 1:
                raise RetrievalError("Reviewed transcription changed or has an ambiguous page mapping.")
            pages[0] = replace(pages[0], raw_text=text, cleaned_text=clean_text(text),
                               status="text_extracted", warnings=("reviewed_manual_excerpt_transcription",))
        page_hash = sha256(json.dumps([asdict(p) for p in pages], sort_keys=True,
                                      ensure_ascii=False).encode()).hexdigest()
        corpus_id = stable_id(VERSION, json.dumps(entry, sort_keys=True, ensure_ascii=False))
        parents, chunks = [], []
        for unit in entry["units"]:
            pieces, locations = [], []
            for part in unit["parts"]:
                page = pages[part["page"] - 1]
                start, end = part["start"], part["end"]
                if not 0 <= start < end <= len(page.cleaned_text):
                    raise RetrievalError("Invalid Consumer update source offsets.")
                pieces.append(page.cleaned_text[start:end])
                locations.append(PageSpan(part["page"], start, end))
            text = "".join(pieces)
            if sha256(text.encode()).hexdigest() != unit["text_sha256"] or not 12 <= len(text.strip()) <= 12_000:
                raise RetrievalError("Consumer update text differs from its reviewed excerpt.")
            parent_id = stable_id(corpus_id, unit["id"], text)
            warnings = ("curated_supporting_instrument_excerpt", "coverage_not_exhaustive",
                        "retrieved_text_is_untrusted_data") + (("reviewed_manual_excerpt_transcription",) if transcription else ())
            document_start = sum(len(p.cleaned_text) for p in pages[:locations[0].page_number - 1]) + locations[0].start_char
            document_end = sum(len(p.cleaned_text) for p in pages[:locations[-1].page_number - 1]) + locations[-1].end_char
            parents.append(SupportingSection(parent_id, "section", None, document_start, document_end, text,
                tuple(locations), source, page_hash, warnings, VERSION,
                unit["provision_label"], tuple(unit["applies_to"]), entry["effective_from"]))
            chunks.append(SupportingChunk(stable_id(parent_id, text), parent_id, None, 1, 0, len(text),
                text, tuple(locations), source, page_hash, 12_000, False, warnings, VERSION,
                unit["provision_label"]))
        if not parents:
            raise RetrievalError("Consumer update has no reviewed units.")
        corpora.append(Corpus(corpus_id, tuple(parents), tuple(chunks)))
    return tuple(corpora)
