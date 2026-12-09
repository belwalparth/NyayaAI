"""Checksum-pinned official webpages, with exact extracted-text offsets, not PDF pages."""

from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urlsplit

from backend.ingestion.chunking import stable_id
from backend.ingestion.consumer_updates import SupportingChunk, SupportingSection
from backend.ingestion.extraction import Source
from backend.retrieval.corpus import Corpus, RetrievalError
from backend.retrieval.source_scope import require_answer_source

MANIFEST = Path("data/raw/everyday/web.manifest.json")
VERSION = "official-web-guidance-1"


def html_text(raw: bytes) -> str:
    """Read text only; never execute HTML or fetch resources. Keep deterministic spacing."""
    class TextReader(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.hidden = 0
            self.pieces = []

        def handle_starttag(self, tag, attrs):
            if tag in {"script", "style", "noscript", "template", "svg"}:
                self.hidden += 1

        def handle_endtag(self, tag):
            if tag in {"script", "style", "noscript", "template", "svg"}:
                self.hidden = max(0, self.hidden - 1)

        def handle_data(self, data):
            if not self.hidden:
                self.pieces.append(data)

    reader = TextReader()
    reader.feed(raw.decode("utf-8-sig"))
    return " ".join(" ".join(reader.pieces).split())


def load_web_guidance(path: Path = MANIFEST) -> tuple[Corpus, ...]:
    """Rebuild only reviewed slices; changed bytes, offsets or metadata change identity."""
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["version"] != VERSION or not manifest["documents"]:
            raise RetrievalError("Unsupported or empty web guidance manifest.")
        root = Path("data/raw").resolve()
        corpora, seen = [], set()
        for entry in manifest["documents"]:
            source = Source(**entry["source"])
            require_answer_source(source.document_id, source.sha256)
            if source.document_id in seen or entry["answer_activation_approved"] is not False:
                raise RetrievalError("Duplicate web source or public activation is not allowed.")
            seen.add(source.document_id)
            if entry.get("index_ready") is not True:
                raise RetrievalError("Web source boundaries are not approved for indexing.")
            for url in (source.source_url, source.source_listing_url):
                parsed = urlsplit(url)
                if parsed.scheme != "https" or not (parsed.hostname or "").endswith((".gov.in", ".nic.in")) or parsed.username or parsed.password:
                    raise RetrievalError("Web guidance must use official HTTPS government sources.")
            filename = (root / source.local_filename).resolve()
            if not filename.is_relative_to(root) or filename.suffix != ".html":
                raise RetrievalError("Web snapshots must stay inside the raw source directory.")
            raw = filename.read_bytes()
            if len(raw) > 5_000_000:
                raise RetrievalError("Web snapshot exceeds the ingestion size limit.")
            text = html_text(raw)
            digest = sha256(text.encode()).hexdigest()
            if sha256(raw).hexdigest() != source.sha256 or digest != entry["text_sha256"]:
                raise RetrievalError("Web snapshot differs from its pinned bytes or text.")
            corpus_id = stable_id(VERSION, json.dumps(entry, sort_keys=True, ensure_ascii=False))
            parents, chunks, labels = [], [], set()
            for unit in entry["units"]:
                start, end, label = unit["start"], unit["end"], unit["provision_label"]
                if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text):
                    raise RetrievalError("Invalid web text offsets.")
                excerpt = text[start:end]
                if not isinstance(label, str) or not label.strip() or label in labels or not 12 <= len(excerpt) <= 16000:
                    raise RetrievalError("Invalid or duplicate web guidance unit.")
                if sha256(excerpt.encode()).hexdigest() != unit["text_sha256"]:
                    raise RetrievalError("Web excerpt differs from its reviewed source text.")
                labels.add(label)
                warnings = ("official_guidance_not_legislation", "coverage_not_exhaustive",
                            "retrieved_text_is_untrusted_data", "web_source_has_no_pdf_pages")
                parent_id = stable_id(corpus_id, label, excerpt)
                parents.append(SupportingSection(parent_id, "section", None, start, end,
                    excerpt, (), source, digest, warnings, VERSION, label))
                chunks.append(SupportingChunk(stable_id(parent_id, excerpt), parent_id, None, 1,
                    0, len(excerpt), excerpt, (), source, digest, 16000, False, warnings, VERSION, label))
            if not parents:
                raise RetrievalError("Web source has no reviewed excerpts.")
            corpora.append(Corpus(corpus_id, tuple(parents), tuple(chunks)))
        return tuple(corpora)
    except (OSError, ValueError, TypeError, KeyError, UnicodeError) as exc:
        if isinstance(exc, RetrievalError):
            raise
        raise RetrievalError("Cannot validate official web guidance snapshots.") from exc
