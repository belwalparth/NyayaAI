# M2 Phase A: embeddings and exact retrieval — guided walkthrough

The developer approved the implementation and dependencies, then requested that
**live indexing remain deferred**. This phase builds and verifies the offline
pipeline and local database. Real semantic search and retrieval quality remain
unmeasured until explicitly enabled with an API key. Answer generation is a later
M2 phase; nothing here produces legal advice.

## What we are building and why

M1 produced text and provenance. M2 adds a way to find passages for a question
whose wording may differ from the Act. An embedding is a numerical representation
of text, not a legal interpretation or a confidence score. We embed chunks and
questions with the same model/settings, then rank their numerical similarity.

```mermaid
flowchart LR
    A[Validated M1 artifacts] --> B[Source snapshots / sections / chunks]
    B --> C[Token preflight and exact-text cache]
    C --> D[Embedding provider: live calls deferred]
    D --> E[Stored chunk vectors]
    Q[Question from stdin] --> V[One query embedding]
    V --> R[Exact cosine search over selected snapshots]
    E --> R
    R --> P[Matched chunks plus deduplicated full parent sections]
```

The four tables in `backend/retrieval/database.py` are:

| Table | What it stores | Why keep it separate? |
| --- | --- | --- |
| `documents` | One source/processing snapshot and provenance | Different Acts and versions must not be silently mixed |
| `sections` | Full parent records, including preserved front matter | Smaller matches can expand to complete section context |
| `chunks` | Passage text, parent link, page offsets, warnings, text fingerprint | Evidence must remain traceable and immutable |
| `embeddings` | Chunk vector, text fingerprint, provider, model, dimensions, token count | Numerical representations can change without replacing legal evidence |

Foreign keys enforce parent relationships. A foreign key is a database rule that
prevents a child from referencing a nonexistent or inconsistent parent. The
composite chunk/section relationship also prevents linking a chunk to a parent
from a different snapshot.

Source/section/chunk records keep the M1 metadata, including uncertainty about
current amendments, dates, layout and legal boundaries. Storing evidence does not
resolve those uncertainties.

## Choices and trade-offs

- **Plain Python and explicit SQL:** readers can follow the actual API request,
  insert, cache check and search expression. No ORM, LangChain or agent framework
  is needed for this baseline.
- **Local PostgreSQL/pgvector:** reproducible development and real SQL integration
  tests. `DATABASE_URL` keeps a later Neon connection possible; no hosted database
  is provisioned now. Adding one database service serves the approved architecture.
- **Hosted embeddings:** small local setup and a model matching the approved plan.
  Live inputs leave the machine and calls are billed. A local embedding model
  would avoid paid provider calls, but adds model downloads/runtime requirements
  and requires its own quality evaluation. We have not compared their quality.
- **`text-embedding-3-small`, 1536 dimensions:** the configured baseline, not a
  measured best model. The code also permits `text-embedding-3-large` explicitly
  reduced to 1536 dimensions. A different dimensionality needs a reviewed schema
  change; unrelated models' vectors are never compared or reused.
- **Exact cosine search:** every eligible vector is compared. For 110 chunks,
  introducing HNSW/IVFFlat would add complexity before demonstrating a need.
- **Full parents returned:** two hits from section 2 produce one complete parent
  record. The retrieval layer does not truncate that parent. A future generation
  context budget must handle oversized context explicitly.

## Read the code in this order

1. `corpus.py`: `load_corpus()` reconstructs the approved M1 output from page records
   and compares every saved field. Modified text, IDs, warnings, spans, provenance,
   missing records and bad parents fail before database import. Counts remain
   explicit source-profile settings: the default is the inspected 40-page,
   107-section Act. This does not independently authenticate text against the PDF.
2. `database.py`: `initialize_database()` creates the vector extension and four
   version-1 tables. `import_corpus()` imports them inside a transaction: the whole
   import succeeds or rolls back. Existing evidence is compared rather than
   silently overwritten. SQL values are bound parameters, not string-built queries.
3. `embeddings.py`: `token_counts()` counts actual model tokens, rejects empty or
   over-8192-token inputs, and never truncates them. `OpenAIEmbedder` makes explicit
   single-input requests with a timeout and automatic retries disabled. Responses
   must match the model, index and dimension; vectors must be finite, representable
   and non-zero. The container downloads the public tokenizer vocabulary at build
   time so offline token checks do not fetch it at runtime.
4. `indexing.py`: `index_missing()` acquires a session advisory lock for the
   snapshot/provider/model. It reuses exact-text cache hits across IDs/snapshots,
   saves each newly successful vector, and releases the lock. A later failure
   leaves earlier successes reusable. The lock prevents two indexers of the same
   snapshot/model from paying for the same pending inputs simultaneously. Different
   snapshots indexed concurrently can still duplicate a not-yet-cached text request.
  A crash after a successful provider response but before its database save can
  also cause a billed request to be repeated; the provider and database cannot be
  committed as one transaction. Provider billing remains the source of truth.
5. `search.py`: `require_ready()` refuses unknown or partially embedded snapshots
   before paying to embed a question. `search_exact()` scopes by selected snapshot
   IDs, provider, model and dimensions, ranks chunks, and returns deduplicated full
   parents. A future application must enforce which snapshots are approved/current;
   this CLI requires explicit selection but does not maintain an approval registry.
6. `evaluation.py`: small section-level recall@k and reciprocal-rank calculations.
   The evaluation CLI defaults to token preflight only. Live evaluation requires
   `--live`, and provisional labels additionally require `--allow-provisional`.

`scripts/index_corpus.py` defaults to a dry run. `--import-only` saves validated
evidence without embedding it; `--check-cache` reports still-needed inputs;
`--live` opts into paid indexing and prints preflight before requests. Its default
per-run ceiling is 50,000 uncached input tokens, adjustable with
`--max-input-tokens`. This is a CLI per-run guard, not a monthly spending cap.

## Understand the similarity calculation

The SQL operator `<=>` computes cosine distance. We sort by increasing distance
and return `1 - distance` as similarity. A deterministic chunk-ID tiebreaker makes
equal-score results stable. There is no approximate vector index.

For a learning example using **synthetic** vectors:

```text
Query: [1, 0]
A:     [1, 0]      similarity 1
B:     [1, 0.1]    similarity about 0.995
C:     [0, 1]      similarity 0
```

The integration tests pad such vectors to the schema's 1536 dimensions. They prove
that the SQL ranking and parent expansion work. Those made-up coordinates have no
legal meaning and do not demonstrate semantic retrieval quality.

Nearest-neighbor search always has nearest results, even for an irrelevant
question. High similarity does not establish truth, current-law applicability,
claim support, or sufficient evidence. Abstention is not implemented merely by
returning a score; answer generation and its safety checks remain deferred.

## Setup and offline commands

From the repository root, with Docker Desktop's Linux engine running:

```powershell
uv sync --locked --group dev
.\.venv\Scripts\python.exe -m scripts.configure_local_db
docker compose build backend
docker compose --profile retrieval up -d --wait db
docker compose run --rm backend python -m scripts.index_corpus
docker compose run --rm backend python -m scripts.index_corpus --import-only
docker compose run --rm backend python -m scripts.index_corpus --check-cache
```

The setup helper generates a random local database password and connection URL in
ignored `.env`, does not print credentials, and preserves existing complete
configuration. It refuses partial or duplicate existing database settings. The
database service reads only its own environment variables; it does not receive
the OpenAI API key. Backend runtime reads `.env` through Compose. No credential,
legal dataset, or evaluation-question file is baked into the image.

The `db` hostname resolves inside Compose, not in host Python. No database port
is published. Development initialization uses the local database owner to enable
the extension; least-privilege hosted roles and deployment configuration require
later review.

PostgreSQL data persists in the `nyayaai_pgdata` named volume. Stop it without
deleting data using:

```powershell
docker compose --profile retrieval stop db
```

Raw legal documents remain mounted read-only; processed artifacts remain writable.
Extraction/chunking still run without the database profile. Do not use volume
deletion as a routine restart or edit credentials after initialization expecting
PostgreSQL's existing password to change automatically.

## Tests

Local unit tests do not load `.env` and skip database integration tests unless an
explicit `TEST_DATABASE_URL` exists:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run the complete suite against the local database inside Docker:

```powershell
docker compose run --rm -T backend sh -c 'TEST_DATABASE_URL=$DATABASE_URL python -m pytest -q -p no:cacheprovider'
```

Each database test creates its own randomly named `test_*` schema and removes
only that schema afterward. Tests require an explicit local database host. They
exercise real pgvector operations using synthetic vectors, and never create
OpenAI embeddings in the development evidence schema.

## Later live commands — deliberately not executed

Only when ready, configure `OPENAI_API_KEY` in ignored `.env` locally. Do not paste
it into chat or add it to build arguments. Then review the dry-run estimate before:

```powershell
docker compose run --rm backend python -m scripts.index_corpus --live
```

The index report supplies the corpus ID. Current imported snapshot:
`fe89e1a6cf90d5929954271b27cb7979bc51947c299772ae7b46c1cf6c637791`.

Search reads a question from standard input so private text need not appear in
shell arguments/history. For interactive use:

```powershell
docker compose run --rm backend python -m scripts.search_corpus --corpus-id fe89e1a6cf90d5929954271b27cb7979bc51947c299772ae7b46c1cf6c637791
```

Repeat `--corpus-id` to search multiple deliberately selected snapshots with the
same query vector. Results print evidence and warnings, not the query itself.
Queries and query vectors are not persisted locally by this implementation.
Live query text is sent to the embedding provider. Avoid debug HTTP logging and
sharing full Compose configuration or container environment inspections.

## Evaluation and what remains unmeasured

Eight draft questions live in
`data/processed/consumer_protection_2019.questions.jsonl`. They are explicitly
**provisional, not legally validated**. Targets identify both document and section,
so section 2 of another Act is not counted as the same evidence. Review the labels
against the exact source snapshot before treating them as a benchmark.

Offline question-token estimate:

```powershell
docker compose run --rm backend python -m scripts.evaluate_retrieval --corpus-id fe89e1a6cf90d5929954271b27cb7979bc51947c299772ae7b46c1cf6c637791
```

Later, live provisional evaluation can be explicitly enabled by adding
`--live --allow-provisional`. Recall@k counts the fraction of labelled source
sections found in the top k chunks; MRR@k averages the reciprocal rank of the
first relevant hit. This section-level baseline can still credit the wrong
definition chunk from section 2. It does not measure whether all qualifications,
related definitions, or claim-supporting passages were retrieved. Fixed-size vs
section-aware retrieval comparison remains a later M2 task.

No real retrieval quality metrics have been produced. No generated answers,
citation-checking results, or claims of legal reliability are implied by passing
unit/integration tests.

## Actual verification results

- Local suite: **90 passed, 8 integration tests skipped** because no host-side
  `TEST_DATABASE_URL` was provided (14.60 seconds).
- Complete container suite with real local PostgreSQL/pgvector: **98 passed**
  (22.95 seconds), with no marker warnings in the final rebuilt image.
- Built image with `--network none` and no API credentials: **90 passed,
  8 database tests skipped** (19.85 seconds). The tokenizer cache works offline.
- Eight real database tests cover schema/import idempotence, foreign keys,
  provider/model cache isolation, exact cosine ordering, parent deduplication,
  incomplete/unknown snapshots, interrupted indexing/resume, evidence-conflict
  rejection, indexing locks, multi-snapshot search and exact-text vector reuse.
- Actual development database: **1 source snapshot, 108 section/front-matter
  records, 110 chunks, 0 live embeddings**. Synthetic vectors are confined to
  disposable test schemas. All 110 real chunk embeddings remain pending.
- Import, token preflight and cache inspection completed without any paid calls.
  Corpus preflight remains 27,984 tokens; provisional evaluation preflight is
  8 questions / 96 tokens and reports `evaluation_run=false`.
- Final image probe: no `.env`, PDF, JSONL, PEM or key files beneath `/app` and
  empty image data directories. Mount probes: raw rejects writes with `EROFS`,
  processed data permits writes. The real `.env` remains ignored and untracked.

The first full database run caught two issues, both fixed before the final run:
`ON CONFLICT DO NOTHING` could hide a mismatched text fingerprint on an existing
row, and cached pgvector results needed explicit `Vector.to_list()` conversion.
The repaired paths have regression coverage in the real database tests.

## Portfolio budget and future documents

Measured corpus preflight: **110 chunks, 27,984 tokens, maximum 1,735 tokens per
chunk**. At the standard `text-embedding-3-small` input rate checked on 2026-12-02
($0.02 per million tokens), a complete first index is approximately **$0.00055968**.
The eight evaluation questions total **96 embedding tokens**. Dry runs, text
imports and synthetic tests make no paid API calls.

This project expects low traffic. Keep one baseline embedding model, reuse exact
text/model cache hits, deduplicate parent context, and evaluate a cost-effective
answer model before selecting it. For illustration, at GPT-6.1 Terra's checked
standard rates ($1/1M input, $5/1M output), 4,000 input and 700 total billable output
tokens cost roughly $0.0075 per answer: $0.75/100, $3.75/500, $7.50/1,000 requests.
Output estimates must include reasoning tokens, not just displayed text. This is
an example, not the selected generation model or a prediction of actual usage.
Hosting, taxes, retries and extra verification calls are excluded. A $5/month
initial API budget is a project target; enforce monthly/request limits in the
later application rather than treating this CLI's token ceiling as a monthly cap.

Adding another Act creates a separate source/processing snapshot. Existing
unchanged embeddings remain usable; exact identical text can reuse vectors across
IDs/snapshots when provider/model/dimensions match. No automatic current-version
selection, corpus deletion, amendment reconciliation or jurisdiction/date filtering
is implemented here.

The Constitution needs a separate ingestion profile for Articles, Parts and
Schedules. Do not force those structures into the current section-only parser or
invent Act numbers for them. This phase makes storage/search support multiple
snapshots; it does not claim the Constitution is ready for ingestion.

## Learning exercise and human review

Trace a chunk through `chunks.parent_section_id` into `sections.section_id`, then
trace its page spans back to the M1 page text. Explain why a stored embedding
cannot replace that provenance.

Read the exact-ranking integration test. Predict the order of A, B and C in the
synthetic example above. Then explain why returning A and B should return only
one parent if they are fragments of the same section.

Finally, explain why a cached vector from a different model cannot be reused,
why adding more Acts does not require re-embedding old unchanged text, and why
passing SQL tests does not show that a real question retrieves sufficient evidence.

Review schema, CLI behavior, cache scope, privacy and the deferred live boundary.
Stop before answer generation or a new phase.

References: [OpenAI embeddings](https://developers.openai.com/api/docs/guides/embeddings),
[embedding model pricing](https://developers.openai.com/api/docs/models/text-embedding-3-small),
[illustrative generation pricing](https://developers.openai.com/api/docs/models/gpt-6.1-terra),
[pgvector exact search](https://github.com/pgvector/pgvector),
[pgvector Psycopg adapter](https://github.com/pgvector/pgvector-python), and
[Psycopg transactions](https://www.psycopg.org/psycopg3/docs/basic/transactions.html).
