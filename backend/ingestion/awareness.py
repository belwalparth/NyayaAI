"""Exact, checksum-bound provision slices for the corpus-first expansion.

Indexing an official snapshot is distinct from approving current-law answers.
There is no inferred consolidation, section numbering or runtime registration.
"""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlparse

from backend.ingestion.chunking import PageSpan, stable_id
from backend.ingestion.consumer_updates import SupportingChunk, SupportingSection
from backend.ingestion.extraction import Source, extract_pages
from backend.retrieval.corpus import Corpus, RetrievalError


ROOT = Path("data/raw")
MANIFEST = ROOT / "awareness/manifest.json"
VERSION = "awareness-excerpts-1"


def load_awareness_corpora(path: Path = MANIFEST, *, for_indexing: bool = False) -> tuple[Corpus, ...]:
    """Reconstruct pinned excerpts, rejecting changed sources and boundaries."""
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["version"] != VERSION or not manifest["documents"]:
            raise RetrievalError("Unsupported or empty awareness source manifest.")
        corpora, identifiers = [], set()
        for entry in manifest["documents"]:
            source = Source(**entry["source"])
            if source.document_id in identifiers:
                raise RetrievalError("Duplicate awareness document identity.")
            identifiers.add(source.document_id)
            host = urlparse(source.source_url).hostname or ""
            if not (host.endswith((".gov.in", ".nic.in"))
                    or host in {"cert-in.org.in", "www.cert-in.org.in"}):
                raise RetrievalError("Awareness sources must use official government domains.")
            filename = Path(source.local_filename)
            target = (ROOT / filename).resolve()
            if not target.is_relative_to(ROOT.resolve()) or filename.suffix.lower() != ".pdf":
                raise RetrievalError("Awareness PDFs must stay inside the raw source directory.")
            if for_indexing and entry["index_ready"] is not True:
                raise RetrievalError("Awareness source boundaries are not approved for indexing.")
            if entry["answer_activation_approved"] is not False:
                raise RetrievalError("This snapshot loader does not activate public answer coverage.")
            pages = extract_pages(target, source)
            if len(pages) != entry["expected_pages"]:
                raise RetrievalError("Awareness PDF page count changed.")
            page_hash = sha256(json.dumps([asdict(p) for p in pages], sort_keys=True,
                                         ensure_ascii=False).encode()).hexdigest()
            corpus_id = stable_id(VERSION, json.dumps(entry, sort_keys=True, ensure_ascii=False))
            parents, chunks, labels = [], [], set()
            for unit in entry["units"]:
                label = unit["provision_label"]
                if not isinstance(label, str) or not label.strip() or label in labels:
                    raise RetrievalError("Awareness provisions need distinct non-empty labels.")
                labels.add(label)
                spans, pieces = [], []
                last_page = 0
                for part in unit["parts"]:
                    number, start, end = part["page"], part["start"], part["end"]
                    if any(type(x) is not int for x in (number, start, end)):
                        raise RetrievalError("Awareness source locations must be integers.")
                    if not last_page < number <= len(pages):
                        raise RetrievalError("Awareness source pages must be ordered and unique.")
                    page = pages[number - 1]
                    if not 0 <= start < end <= len(page.cleaned_text):
                        raise RetrievalError("Invalid awareness source offsets.")
                    pieces.append(page.cleaned_text[start:end])
                    spans.append(PageSpan(number, start, end))
                    last_page = number
                text = "".join(pieces)
                if not spans or not 12 <= len(text.strip()) <= 30_000:
                    raise RetrievalError("Awareness provision is empty or requires a smaller structural unit.")
                if sha256(text.encode()).hexdigest() != unit["text_sha256"]:
                    raise RetrievalError("Awareness excerpt differs from the pinned source text.")
                warnings = ("curated_source_snapshot", "coverage_not_exhaustive",
                            "current_law_answer_review_pending", "layout_and_footnotes_retained",
                            "retrieved_text_is_untrusted_data")
                if any(pages[s.page_number - 1].warnings for s in spans):
                    warnings += ("source_page_requires_review",)
                parent_id = stable_id(corpus_id, label, text)
                offset = sum(len(p.cleaned_text) for p in pages[:spans[0].page_number - 1]) + spans[0].start_char
                end_offset = sum(len(p.cleaned_text) for p in pages[:spans[-1].page_number - 1]) + spans[-1].end_char
                # None prevents articles, rules and amendment sections from being
                # misrepresented as principal-Act integer section citations.
                parents.append(SupportingSection(parent_id, "section", None, offset, end_offset,
                    text, tuple(spans), source, page_hash, warnings, VERSION, label, (),
                    unit.get("effective_from", "")))
                chunks.append(SupportingChunk(stable_id(parent_id, text), parent_id, None, 1, 0,
                    len(text), text, tuple(spans), source, page_hash, 30_000, False, warnings, VERSION, label))
            if not parents:
                raise RetrievalError("Awareness document has no pinned provisions.")
            corpora.append(Corpus(corpus_id, tuple(parents), tuple(chunks)))
        return tuple(corpora)
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        if isinstance(exc, RetrievalError):
            raise
        raise RetrievalError("Cannot validate awareness sources; check manifest and source PDFs.") from exc
