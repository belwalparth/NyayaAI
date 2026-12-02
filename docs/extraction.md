# M1 Phase A: legal document extraction

Phase A was accepted for progression. Section-aware chunking is now implemented
and awaiting separate Phase B review; see the [chunking walkthrough](chunking.md).

## Setup and run

For the container workflow, see [incremental containerization](containers.md).

Run from the repository root in PowerShell. Python 3.12 is required; `uv` can
manage the interpreter and the project environment.

```powershell
uv sync --locked --group dev
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.extract_document
```

No API keys, database, or environment variables are needed. `.env` stays local
and ignored; `.env.example` documents that no settings are currently required.
`pyproject.toml` declares PyMuPDF and pytest; `uv.lock` records the exact resolved
dependencies. A fresh project environment was created for this implementation.

Optional paths:

```powershell
.\.venv\Scripts\python.exe -m scripts.extract_document --pdf "data/raw/CP Act 2019_1732700731.pdf" --source data/raw/consumer_protection_2019.source.json --output data/processed/consumer_protection_2019.pages.jsonl
```

## Source and provenance

The existing original PDF is retained in `data/raw/`. The Department of Consumer
Affairs [official listing](https://consumeraffairs.gov.in/pages/consumer-protection-acts)
links the [source PDF](https://consumeraffairs.gov.in/public/upload/files/CP%20Act%202019_1732700731.pdf).
A fresh official download was compared in memory with the local original:

- Verified at: `2026-12-02T03:41:30.5188069Z`.
- Size: 1,236,998 bytes; 40 pages.
- Both SHA-256 checksums: `0ae7f82ab5b77d50087cd4cd2dd2dbc12755c0bdb31371fdefd042b020d50756`.
- Original acquisition time is unknown and remains `null`; verification time is
  not substituted for the acquisition time.

The manifest identifies the Consumer Protection Act, 2019, No. 35 of 2019, and
the Gazette publication dated 9 August 2019. It explicitly leaves current
amendment/corrigendum coverage, territorial applicability, and provision-specific
commencement unverified. This is a source extraction artifact, not a verified
statement of currently applicable law.

## Code and data flow

1. `scripts/extract_document.py` parses file paths and reports errors and counts.
2. `load_source()` validates the manifest's required fields, HTTPS URLs, checksum,
   and timezone-aware timestamps. These format checks do not authenticate a website;
   official-source curation and the recorded download comparison establish provenance.
3. `extract_pages()` checks the PDF bytes against that checksum before extraction.
   It opens the PDF with PyMuPDF and extracts each physical page in content order
   using `get_text("text", sort=False)`.
4. `clean_text()` normalizes CRLF/CR to LF and removes trailing ASCII spaces/tabs
   from each line. It preserves leading indentation, blank lines, internal spacing,
   wording, punctuation, numbering, hyphenation, headers, and footnotes.
5. `write_pages()` writes UTF-8 JSONL: one self-contained JSON record per page,
   including original and cleaned text, one-based PDF page number, status, warnings,
   source manifest, PyMuPDF version, and extraction version.

Provenance is duplicated in each page record so that a copied record remains
traceable. This increases file size but avoids a separate lookup for review.
Extraction performs no network requests. Re-running against the same inputs and
locked environment produces identical record bytes; there is no per-run timestamp.

Missing files, malformed metadata, checksum mismatches, corrupt PDFs, and encrypted
PDFs produce explicit errors. The CLI refuses to overwrite either input path and
extracts the entire document before opening the output. A successful run replaces
an existing output file; retain a copy yourself if comparing extraction versions.

## Status checks

- `no_machine_readable_text`: zero non-whitespace characters. The page is retained
  and flagged; it may be blank or image-only. OCR is not attempted.
- `sparse_text`: 1–39 non-whitespace characters. This is a review heuristic for
  sparse or potentially partial extraction, not a correctness threshold.
- `text_extracted`: at least 40 non-whitespace characters. This does not prove
  completeness or correct reading order.
- A Unicode replacement character adds an encoding warning. Garbled legacy fonts
  can still produce ordinary characters, escaping this check.

## Actual validation results

- Unit/CLI tests: **22 passed**, covering legal-character preservation and cleaning
  idempotence, page ordering, blank/image-only/sparse pages, original text retention,
  provenance round-trip, repeatable output, invalid metadata, missing files,
  checksum mismatch, corrupt/encrypted PDFs, and input/output protection on failure.
- Actual Act: **40 records**, all `text_extracted`; **0 automated page warnings**.
- Original extracted characters: **127,896**; Unicode replacement characters: **0**.
- Visual spot checks: rendered PDF pages **1, 4, and 40** compared with extracted
  text. Sampled English text retained the section 1 title, definition clauses and
  exceptions on page 4, and the repeal continuation on page 40. These spot checks
  do not validate every character or establish legal accuracy.

Sample below is an excerpt of the actual page 1 record. The full record also
contains `raw_text`, complete `cleaned_text`, and the full source manifest:

```json
{
  "page_number": 1,
  "status": "text_extracted",
  "warnings": [],
  "pymupdf_version": "1.27.2.2",
  "extraction_version": "1"
}
```

An actual text excerpt on that page:

```text
1. (1) This Act may be called the Consumer Protection Act, 2019.
```

## Known limitations and review exercise

PDF content order differs from visual reading order: page 1 starts with its margin
heading, and page 40 emits its continuation before its header. Keeping content
order avoids imposing a potentially incorrect rearrangement. PyMuPDF describes
these ordering limits in its [text extraction documentation](https://pymupdf.readthedocs.io/en/latest/recipes-text.html).

Some Hindi Gazette masthead text on page 1 extracts as garbled Latin characters
because of legacy font encoding. The visually displayed Hindi is not faithfully
represented in the extracted string. No OCR or font repair is performed, and the
zero-warning result must not be read as proof of good encoding throughout.
Images, layout, signatures, and legal section boundaries are not represented as
structured evidence. Text-bearing pages can still contain missed image text.
No section IDs are inferred in Phase A.

For review, compare PDF pages 1, 4, and 40 with JSONL lines 1, 4, and 40:

1. Check wording, numbering, negations, exceptions, punctuation, and page boundaries.
2. Compare `raw_text` and `cleaned_text`; identify only allowed whitespace changes.
3. Confirm provenance and the explicit unverified legal-version/date status.
4. Run the commands above and compare their reported counts with this report.

Learning exercise: explain why automatically deleting margin headings or joining
hyphenated lines could change evidence. Follow one page through manifest validation,
checksum verification, extraction, cleaning, status detection, and JSON serialization.

Phase A itself contains no chunking, embedding, database, LLM, or frontend logic.
The approved Phase B adds chunking separately; M1 completion still requires review.
