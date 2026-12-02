# M1 Phase B: guided section-aware chunking

Phase A extraction/containerization was accepted when the developer requested
chunking. Phase B's approach and 6,000-character soft limit were then approved.
This implementation is ready for human review; M1 is not yet complete.

## What problem are we solving?

A PDF page is a physical location, not a legal unit. A section can start near the
bottom of one page and continue on another. The Consumer Protection Act source
has section 2 beginning on page 2 and continuing onto page 10; section 107 spans
pages 39–40. Page-sized chunks could separate qualifications from the provisions
they qualify.

A chunk is a passage we may retrieve later when answering a question. At this
stage we are preparing auditable passages, not answering questions or measuring
retrieval quality. A section is its full parent context; smaller structural
chunks refer back to that parent.

```mermaid
flowchart LR
    P[Extracted page records] --> V[Validate pages and provenance]
    V --> S[Identify sequential section starts]
    S --> R[Preserve complete section intervals]
    R --> C[Group validated numbered units]
    R --> F[Full sections and front matter]
    C --> O[Chunks with parent IDs and page offsets]
```

## Alternatives and the choice you approved

| Approach | Advantage | Difficulty |
| --- | --- | --- |
| One page per chunk | Easy to implement and cite | Legal provisions cross pages |
| Fixed character/token windows | Predictable sizes | Can cut through a rule, explanation or proviso |
| One section per chunk | Retains the complete section | Section 2 alone is 24,519 cleaned characters |
| Full sections plus structural subchunks | Preserves parent context and allows smaller passages | Requires numbering validation, fallback behavior and human review |
| An LLM or parsing framework | Could help with complex formatting later | Adds dependencies, nondeterminism or hidden behavior before we have a baseline |

We chose full sections plus structural subchunks with plain Python. Core logic
remains visible and testable, no API calls or new dependencies are needed, and
ambiguous cases remain intact. This is a conservative baseline, not a claim that
rule-based parsing understands legal meaning.

The 6,000-character limit is **soft**, not a token limit. It helps group nearby
units without cutting one merely to meet a size target. Characters do not map
one-to-one to model tokens. This is a starting configuration approved for this
phase; future retrieval evaluation must determine useful sizes. There are no
retrieval quality or cost measurements yet.

## Read the resulting code in this order

1. `backend/ingestion/chunking.py`: the `PageSpan`, `SectionRecord` and
   `ChunkRecord` dataclasses describe the output. A dataclass is a typed record
   with named fields rather than an unstructured dictionary.
2. `load_pages()` reads JSONL, constructs the existing typed source/page records,
   and hashes the exact input file. `validate_pages()` rejects missing, duplicate,
   reordered or textless pages; mixed provenance/versions; inconsistent cleaning;
   and inconsistent extraction statuses.
3. `build_chunks()` finds line-start Arabic section numbers followed by a dot and
   horizontal whitespace. It requires the complete expected sequence. For this
   inspected source, that is 1 through 107 across 40 pages. Counts are explicit
   CLI settings, not inferred evidence that an arbitrary document is complete.
4. The function concatenates the pages' cleaned strings without adding characters.
   Each section occupies the interval from its candidate start to the next section
   start; the last section extends to the document end. Text preceding section 1
   is saved as `front_matter`, with no invented section number and no retrieval
   chunk. Nothing is silently discarded.
5. `structural_ranges()` keeps sections at or below the soft limit whole. For
   longer sections, it looks for a consistent sequence of top-level `(1)`, `(2)`,
   etc., including `(1)` immediately after the section number. It groups complete
   neighboring units up to the soft limit. Alphabetic/roman subclauses, provisos
   and explanations remain inside these units. Uncertain numbering keeps the
   entire section whole with warnings.
6. `page_spans()` maps each resulting interval back to cleaned page strings.
   `write_jsonl()` serializes full sections and chunks separately, with explicit LF
   record separators so Windows/Linux serialization matches for the same input.
   `scripts/chunk_document.py` supplies the CLI and reports counts/warnings.

There is no added overlap: complete chunks partition each parent section. Parent
section files intentionally duplicate the text represented in the chunk file;
coverage checks do not count that as accidental duplication. Coverage means every
source character appears exactly once in the reconstructed document records, and
every section character appears exactly once among that section's ordered chunks.

## How provenance and offsets work

Each section and chunk carries the existing source metadata: Act title/number,
jurisdiction caveat, official source URLs, PDF checksum, verified timestamp, and
unverified current-version/effective-date status. It also contains the SHA-256 of
the **input pages JSONL file**. This distinguishes two different extracted
artifacts even if they originated from the same PDF.

IDs are deterministic hashes. Section IDs incorporate the chunking version,
document identity, source checksum, page-artifact checksum, section number and
text; chunk IDs incorporate their parent and text range. The same inputs give the
same IDs. Re-extraction or even a change in the input JSONL's line endings can
change the input-artifact checksum and IDs. These are internal evidence IDs, not
verified legal citations.

`start_char` is inclusive and `end_char` exclusive. They are Python character
positions in a page's `cleaned_text`, not byte offsets or PDF coordinates. For
example, the final section 2 chunk has:

```json
{
  "section_number": 2,
  "chunk_index": 4,
  "page_spans": [
    {"page_number": 8, "start_char": 934, "end_char": 2762},
    {"page_number": 9, "start_char": 0, "end_char": 3150},
    {"page_number": 10, "start_char": 0, "end_char": 1877}
  ],
  "requires_parent_context": true
}
```

To reconstruct its text, take `cleaned_text[934:2762]` from page 8, followed by
the stated slices from pages 9 and 10. Tests check this reconstruction against
the saved text, including Unicode characters and sections that cross pages.

`requires_parent_context=true` means the section was split. Future retrieval must
fetch the full parent before treating that fragment as complete context. The flag
does not implement retrieval or automatically follow legal dependencies. `false`
means the whole section is present, not that definitions or exceptions in other
sections are unnecessary.

## Difficulties and failure behavior

Section 38 contains a wrapped cross-reference of this shape:

```text
... sub-sections (1) and
(2) shall be called in question ...
```

The line-start `(2)` resembles a subsection marker. Treating every such match as
a boundary gives a numbering sequence like `1, 2, 3, 4, 5, 2, 6, ...`. The code
keeps section 38 whole and flags `ambiguous_structural_boundaries`,
`oversized_unsplit_section` and `oversized_chunk`. It does not silently discard
the inconvenient match or infer the intended structure.

The final numbered definition in section 2 exceeds the soft limit. Its complete
unit is retained, including internal exceptions/explanations and extraction
artifacts, and flagged `oversized_chunk`. Truncating it would make the size look
better while losing evidence.

Further limitations:

- Pattern/sequence checks cannot prove legal hierarchy. A false boundary can
  still have a plausible sequence. All records retain a warning that boundaries
  are not independently legally verified. Structural splits require review.
- Layout artifacts remain. The last section 2 chunk includes the following
  `CHAPTER II` heading before section 3 begins. Section 1 contains displaced
  Gazette masthead material; section 107 retains publication/signature material.
  These are candidate section intervals, not clean typeset legal sections. We
  do not guess heading ownership or delete text without an auditable layout step.
- Existing font-encoding and reading-order defects carry forward. There is no
  OCR, layout reconstruction, title inference or semantic exception detector.
- Numbering such as `2A`, tables of contents, schedules or amended/reordered
  section schemes are outside this profile. Explicit counts and sequence checks
  reject many mismatches; additional source-specific review is still required.
- Missing/textless pages fail the run. Sparse pages or source warnings propagate
  a review flag. Fix or review the source extraction rather than inventing text.
- Input checksum checks identify artifacts, not their legal correctness. The
  chunker does not redownload or re-extract the PDF to authenticate page text.
- Output paths must be distinct from each other and the input. Validation finishes
  before either output is opened. Writes to two outputs are not one atomic
  transaction; an I/O failure can leave one output updated. Rerun successfully
  and compare provenance before using the pair.

## Commands and actual results

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m scripts.chunk_document
.\.venv\Scripts\python.exe -m pytest -q
```

Container workflow (no new service or dependency):

```powershell
docker compose build backend
docker compose run --rm backend python -m scripts.chunk_document
docker compose run --rm backend python -m pytest -q -p no:cacheprovider
```

Defaults consume `data/processed/consumer_protection_2019.pages.jsonl` and write:

- `data/processed/consumer_protection_2019.sections.jsonl`
- `data/processed/consumer_protection_2019.chunks.jsonl`

The CLI supports `--pages`, `--sections`, `--chunks`, `--expected-pages`,
`--expected-sections` and `--soft-limit`. Changing expected counts to make a
failing document pass is not a substitute for checking the official source.

Actual verification:

- **55 tests passed locally**, including 33 new chunking tests and the 22 existing
  extraction tests. **55 passed in the rebuilt container** (15.57 seconds).
- **107 candidate sections**, **1 preserved front-matter record**, **110 chunks**.
- All **127,891 cleaned source characters** are covered. Actual-artifact checks
  reconstructed every section/chunk from its page spans and reassembled each
  section from its children with no character loss or accidental duplication.
- Only section 2 was split: four chunks of **5,818**, **5,917**, **5,929** and
  **6,855** characters. The final chunk starts at numbered definition `(47)`.
- Two chunks exceed the soft limit: section 2's final unit (**6,855**) and the
  complete ambiguous section 38 (**8,144**).
- Section 107 correctly retains its continuation from pages **39 and 40**.
- Container comparison outputs (`*.container.sections.jsonl` and
  `*.container.chunks.jsonl`) are byte-for-byte identical to local outputs when
  consuming the same page artifact.

These are structural/coverage results, not legal validation or retrieval metrics.
Section titles, current amendments/corrigenda and commencement remain unverified.

## Guided exercise and review checkpoint

Read `test_long_subsections_keep_provisos_explanations_and_roman_clauses` and
`test_ambiguous_or_unavailable_units_stay_whole` in
`backend/tests/test_chunking.py`. Predict the chunks before running:

```powershell
docker compose run --rm backend python -m pytest backend/tests/test_chunking.py -q -p no:cacheprovider
```

Then explain:

1. Why a page boundary is not a safe legal boundary.
2. Why the first unit of a section must retain its introductory wording.
3. Why the 6,855-character unit stays intact despite a 6,000-character limit.
4. Why `requires_parent_context` must affect future retrieval behavior.
5. Why exact coverage tests can pass even when a semantic boundary is wrong.

For human review, compare section 2's final chunk and complete section 38 against
the PDF. Trace section 107 across pages 39–40. Confirm the oversized/ambiguity
warnings, inspect retained layout artifacts, and explain the page spans in the
sample above. Stop for review before M2.
