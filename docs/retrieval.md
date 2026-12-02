# M2 Phase A: embeddings and exact retrieval — guided walkthrough

The developer approved the implementation and dependencies, initially deferring
live indexing. On 2026-12-02, the developer explicitly approved live indexing and
the eight-question provisional evaluation. Both have now completed; measured
results and the observed retrieval failure appear below. Answer generation is a
later M2 phase; nothing here produces legal advice.

## What we are building and why

M1 produced text and provenance. M2 adds a way to find passages for a question
whose wording may differ from the Act. An embedding is a numerical representation
of text, not a legal interpretation or a confidence score. We embed chunks and
questions with the same model/settings, then rank their numerical similarity.

```mermaid
flowchart LR
    A[Validated M1 artifacts] --> B[Source snapshots / sections / chunks]
    B --> C[Token preflight and exact-text cache]
    C --> D[Embedding provider: explicit live opt-in]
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

## Live commands — require explicit opt-in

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

The initial offline phase produced no real retrieval metrics. The later approved
live baseline below measures retrieval against provisional section labels only.
No generated answers, citation-checking results, or claims of legal reliability
are implied by passing unit/integration tests or these retrieval scores.

## Initial offline verification results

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

## Approved live baseline: 2026-12-02

The developer approved indexing the existing snapshot and evaluating the eight
provisional questions before answer generation. No retrieval code, model,
question wording or labels were changed for this run.

- Snapshot: `fe89e1a6cf90d5929954271b27cb7979bc51947c299772ae7b46c1cf6c637791`.
- Model: `text-embedding-3-small`, 1536 dimensions; exact cosine search, top 5 chunks.
- Indexing: 110 successful new embedding requests, 27,984 preflight input tokens.
  A subsequent cache check reported zero pending chunks and zero pending tokens.
- Evaluation: 8 successful query embedding requests, 96 preflight input tokens.
  Provider billing totals were not queried; these counts are not an invoice.
- Mean section recall@5: **0.875**; MRR@5: **0.75**. Five questions found their
  expected section first, two found it second, and one missed it in the top five.
- Evaluation CLI elapsed time including query embeddings and database work:
  **34.64 seconds**. Captured `search_exact` calls took approximately **0.062
  seconds total**. These are one-run observations, not a latency benchmark.
- Existing tests rerun: **90 passed, 8 skipped** locally; **98 passed** with real
  PostgreSQL/pgvector in Docker. Test vectors remain in disposable schemas.

The [saved JSON report](../data/processed/consumer_protection_2019.retrieval-baseline.json)
contains question text, provisional targets, ranked chunk IDs, section numbers,
similarities, text previews, parent counts, timings and run timestamp. It contains
only the curated public benchmark questions, not private user queries or vectors.

| Question ID | Expected section | Retrieved sections, in rank order | First expected rank |
| --- | --- | --- | --- |
| definitions | 2 | 2, 2, 2, 35, 20 | 1 |
| recall | 20 | 20, 87, 2, 82, 39 | 1 |
| advertisements | 21 | 89, 21, 91, 2, 39 | 2 |
| complaint | 35 | 48, 36, 62, 34, 38 | Miss |
| mediation-referral | 37 | 37, 79, 77, 80, 76 | 1 |
| limitation | 69 | 69, 38, 47, 39, 65 | 1 |
| manufacturer | 84 | 84, 82, 86, 87, 85 | 1 |
| liability-exceptions | 87 | 84, 87, 82, 85, 86 | 2 |

Inspection against the stored source snapshot shows a concrete failure: the
complaint question asks about making a complaint, but its first result is section
48's text about transferring an existing complaint. The expected section 35's
stored text describes who may file, electronic filing and accompanying fees.
Semantic similarity found overlapping vocabulary without identifying the intended
procedure. This is an observation about the stored snapshot, not verification of
current legal requirements. Do not change the label or widen k just to hide the
miss. Keyword/hybrid retrieval or including verified section headings in embedding
inputs could be tested later against this unchanged baseline; neither was added.

For definitions, the first three chunks share section 2 and expand to one full
parent, giving three unique parents from five hits. A section-level hit alone
does not prove all requested definitions were found in the matched chunks. Parent
expansion preserves broader context but also creates a later generation-budget
decision. The remaining questions each returned five unique parents.

All eight labels remain provisional. The small, provision-oriented question set
does not measure realistic user scenarios, out-of-scope questions, amendments,
abstention, answer correctness or citation support. Related retrieved sections may
also be relevant even when absent from the single-section labels. Human label
review and the fixed-size versus section-aware comparison remain pending.

Learning exercise: compare the complaint question's wording with stored sections
35 and 48. Explain why vocabulary overlap can rank 48 first, and why that result
does not justify generating filing instructions. Then compute MRR by hand:
`(1 + 1 + 1/2 + 0 + 1 + 1 + 1 + 1/2) / 8 = 0.75`.

Human review is the next step. No answer generation was implemented or executed.

## Expanded evaluation before answer generation

After accepting the initial engineering baseline, the developer approved stronger
evaluation before generation. Retrieval, corpus chunking and the embedding model
were left unchanged. The original eight-question JSONL and its original measured
report are preserved.

Artifacts:

- [Expanded questions](../data/processed/consumer_protection_2019.questions-expanded.jsonl):
  eight original questions, eight paraphrases, eight everyday scenarios and eight
  unsupported requests. The original complaint wording is preserved.
- [Snapshot label notes](../data/processed/consumer_protection_2019.label-review.json):
  source and processing fingerprints, section IDs, page spans, text anchors and
  qualifications for all eight target sections. File hashes identify the original
  and expanded datasets and the historical report.
- [Measured expanded report](../data/processed/consumer_protection_2019.retrieval-expanded.json):
  all rankings, per-category metrics, dataset hash and timestamp.

This label check was an agent inspection of the stored official Gazette text.
The original section targets were retained, not independently legally validated.
All labels remain `provisional`; current amendments, commencement, rules and
case-specific applicability were not verified. The manufacturer scenario targets
both sections 84 and 87 because it explicitly asks for grounds and exceptions.
No single-section match can earn full recall for that two-target question.

### Label and metric contract

Supported records use `expected_behavior: "retrieve"` (also the default for the
original format) and a nonempty `expected_evidence` list. Unsupported records use
`expected_behavior: "abstain"`, an empty evidence list and a reason. Here "abstain"
is the desired future answer behavior, not an implemented decision. Reasons
distinguish unrelated law, missing rules/portal information, unverified current
coverage and an individual outcome the corpus cannot determine.

An unsupported question can retrieve related material. For example, a request
for the exact current filing fee may retrieve section 35, which refers to a
prescribed fee but does not supply the requested current amount. Empty target
lists mean the corpus cannot support the full requested answer, not that every
passage is irrelevant. A future answer could explain the limit using available
evidence without inventing the missing detail.

`load_questions()` validates that labels and expected behavior agree.
`score_ranking()` still requires nonempty targets. `summarize_results()` excludes
unsupported probes from recall and MRR and reports `null` for abstention accuracy.
The CLI embeds each curated question, runs the existing exact search, records
the ranked evidence and scores only supported cases. Category scores keep the
original question group visible instead of mixing it silently with new wording.

The live CLI checks that targets exist in the selected snapshots before paying
for queries. `--output` saves a report and refuses to overwrite an existing file;
without `--live` it only counts tokens and writes no report. No dependencies,
database schema, ranking algorithm, similarity threshold or generation logic
were added. Reports should contain only curated benchmark questions; do not use
this report-writing path to persist private user queries.

### Measured run

The run completed on 2026-12-02 with 32 query embedding requests and 612 preflight
input tokens, reusing the existing chunk vectors. Provider billing totals were
not queried. The end-to-end evaluation took 16.83 seconds, a single observation.

| Group | Supported questions | Mean section recall@5 | MRR@5 |
| --- | --- | --- | --- |
| Original questions, fresh run | 8 | 1.000 | 0.7750 |
| Paraphrases | 8 | 1.000 | 1.0000 |
| Scenarios | 8 | 1.000 | 0.9375 |
| All supported questions | 24 | 1.000 | 0.9042 |
| Unsupported probes | 0 (8 probes) | Not scored | Not scored |

All 24 supported questions retrieved all their labelled target sections within
five chunks; 20 had a relevant section first. The scenario about seller misuse
ranked section 86 before the target section 87. Unsupported requests all returned
five chunks, as expected for this search function. The current-fee request ranked
section 35 first with similarity about 0.562; this illustrates related evidence
without the requested detail. No abstention success or failure rate is claimed.

The original complaint question's target section 35 appeared at rank five in
this fresh run, compared with a miss in the historical baseline. Section 48 still
ranked first. Similarities differ slightly between fresh query-embedding runs
(section 48: approximately 0.653473 previously, 0.653530 now); the cause of those
differences has not been isolated. Do not attribute the recall change from 0.875
to 1.0 on the original group to a retrieval improvement. The saved historical miss
remains a regression case, and the new observation exposes fragility at the
top-five cutoff. Future controlled comparisons should reuse identical benchmark
query vectors as well as corpus vectors to isolate retriever changes. Query
vectors were not saved by this run.

These questions share eight provision families; the paraphrases and scenarios
are correlated, not 24 independent legal topics. Scenario prompts are scaffolded
and often name the intended procedure or authority, making them easier than many
real user questions. Perfect recall on this small development set is not evidence
of general legal reliability, complete claim support or safe answering. Human
label review and a broader independent challenge set remain necessary. No
similarity cutoff was tuned against the unsupported probes.

Reproduce preflight, then explicitly opt into a fresh run with a new output name:

```powershell
docker compose run --rm -T backend python -m scripts.evaluate_retrieval --corpus-id fe89e1a6cf90d5929954271b27cb7979bc51947c299772ae7b46c1cf6c637791 --questions data/processed/consumer_protection_2019.questions-expanded.jsonl
docker compose run --rm -T backend python -m scripts.evaluate_retrieval --corpus-id fe89e1a6cf90d5929954271b27cb7979bc51947c299772ae7b46c1cf6c637791 --questions data/processed/consumer_protection_2019.questions-expanded.jsonl --live --allow-provisional --output data/processed/consumer_protection_2019.retrieval-expanded-rerun.json
```

Verification: **101 passed, 8 skipped** locally, and **109 passed** in Docker
with PostgreSQL/pgvector. Tests cover preservation of original questions,
snapshot anchors, invalid behavior/target combinations, metric denominators,
null unsupported scores, output protection, missing-target rejection before
provider calls and offline preflight. No paid API calls are made by tests.

Learning exercise: compare the current-fee probe with its first section-35 hit.
Identify what the text supports and what is missing. Then explain why counting
that hit as a successful answer would be wrong, even though its section is real.
Finally, explain why a rank-five boundary flip can change recall@5 without fixing
the complaint question's wrong first result.

Stop for review of the dataset and these limits before answer generation.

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

Review schema, CLI behavior, cache scope, privacy and the live baseline's miss.
Stop before answer generation or a new phase.

References: [OpenAI embeddings](https://developers.openai.com/api/docs/guides/embeddings),
[embedding model pricing](https://developers.openai.com/api/docs/models/text-embedding-3-small),
[illustrative generation pricing](https://developers.openai.com/api/docs/models/gpt-6.1-terra),
[pgvector exact search](https://github.com/pgvector/pgvector),
[pgvector Psycopg adapter](https://github.com/pgvector/pgvector-python), and
[Psycopg transactions](https://www.psycopg.org/psycopg3/docs/basic/transactions.html).
