# M2/M3 retrieval — guided walkthrough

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

The [saved JSON report](../data/reports/consumer_protection_2019.retrieval-baseline.json)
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
- [Snapshot label notes](../data/reports/consumer_protection_2019.label-review.json):
  source and processing fingerprints, section IDs, page spans, text anchors and
  qualifications for all eight target sections. File hashes identify the original
  and expanded datasets and the historical report.
- [Measured expanded report](../data/reports/consumer_protection_2019.retrieval-expanded.json):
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
docker compose run --rm -T backend python -m scripts.evaluate_retrieval --corpus-id fe89e1a6cf90d5929954271b27cb7979bc51947c299772ae7b46c1cf6c637791 --questions data/processed/consumer_protection_2019.questions-expanded.jsonl --live --allow-provisional --output data/reports/consumer_protection_2019.retrieval-expanded-rerun.json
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

## Ollama-first answer generation

The developer approved the generation design, then selected Ollama-first testing
with the already installed `phi4:14b`. OpenAI still supplies the existing corpus
and fresh-query embeddings. Local generation calls only the native Ollama API;
it receives no OpenAI credentials. No additional dependencies or model downloads
were introduced. Model generation and retrieval remain separate.

### Follow the code

1. `backend/generation/replay.py` reads one saved benchmark ranking and validates
   its snapshot, chunk IDs and section numbers against the reconstructed local
   corpus. Saved previews and provisional expected labels never become model
   evidence. Full parent text comes from validated corpus records. Explicit
   `top_k` controls how many ranked chunks are replayed.
2. `backend/generation/answers.py` gives complete, deduplicated parents IDs such as
   `E1`. The JSON contract contains status, cited claims, clarification questions
   and limitations. Every claim needs an evidence ID and a supporting quote.
3. `backend/generation/ollama.py` places instructions and the schema in the system
   message. The user question, full evidence, metadata and source warnings are
   serialized as untrusted data. The prompt instructs the model to preserve
   qualifications, ask for material facts, and acknowledge missing or outdated
   coverage. Model instructions are a defence to evaluate, not a guarantee.
4. Before calling Ollama, the client reserves one token per serialized UTF-8 byte
   plus 512 template tokens and the output allowance. This intentionally
   conservative estimate is not an exact Phi tokenizer count and may reject
   evidence which would fit. Parents are never shortened or silently dropped.
   A smaller `top_k` is an explicit experiment, not an automatic fallback.
   The requested context must also fit the installed model's reported maximum.
5. Native `/api/chat` uses a JSON schema, temperature 0, seed 7, explicit context
   and output limits, and nonstreaming output. The client rejects remote model
   metadata, external URLs, redirects, incomplete responses and output-limit
   termination. Local HTTP requests bypass environment proxies. Requests have a
   timeout and no automatic retries; `keep_alive: "0"` asks Ollama to unload after
   each request to release memory, with extra cold-load latency on later calls.
6. `validate_answer()` rejects malformed/duplicate JSON fields, inconsistent
   statuses, uncited claims, unknown IDs and quotes that do not occur in the
   cited section. Only whitespace is normalized for quote matching. Python then
   attaches source URLs, Act/section metadata and page spans from trusted records.
   Operational errors produce no generated answer, rather than being counted as
   a successful abstention.

An `answered` response must have claims and no clarification questions.
`needs_clarification` must have questions and no claims. `insufficient_evidence`
must have neither claims nor questions, and explains the gap in limitations.
All responses require limitations, and a fixed notice identifies snapshot/version
uncertainty and the legal-information purpose.

**These checks verify traceability, not claim support.** A model can attach an
existing quote to an unsupported conclusion. The returned envelope explicitly
sets `claim_support_verified: false`; a regression test demonstrates this limit.
Human inspection remains necessary, and citation validation must not be described
as legal validation or a semantic verifier.

### CLI usage and privacy

Host Python can replay saved rankings without a database or embedding request.
Default execution is preflight only. For example:

```powershell
.\.venv\Scripts\python.exe -m scripts.answer_question --replay-report data/reports/consumer_protection_2019.retrieval-expanded.json --question-id limitation --top-k 1
.\.venv\Scripts\python.exe -m scripts.answer_question --replay-report data/reports/consumer_protection_2019.retrieval-expanded.json --question-id limitation --top-k 1 --live
```

`OLLAMA_BASE_URL`, `OLLAMA_MODEL` and `OLLAMA_NUM_CTX` are documented in
`.env.example`; host scripts read environment variables, not `.env` automatically.
Defaults are localhost port 11434, `qwen2.5:3b`, and 8,192 context. Output defaults
to 900 tokens and timeout to 180 seconds. The installed Phi model reports a
16,384-token maximum during the initial test, but memory requirements increase
with context. Phi-4 was subsequently removed at the developer's request; the
smaller-model test is described below.

For a fresh end-to-end question, use the existing Compose database and runtime
environment injection, and point the container to Docker Desktop's host:

```powershell
docker compose --profile retrieval up -d --wait db
docker compose run --rm -e OLLAMA_BASE_URL=http://host.docker.internal:11434 backend python -m scripts.answer_question --corpus-id fe89e1a6cf90d5929954271b27cb7979bc51947c299772ae7b46c1cf6c637791 --top-k 1 --live
```

Enter the question on stdin. Fresh live mode makes a paid OpenAI query-embedding
request before local generation; it can spend on that embedding even if the
retrieved context later exceeds the generation guard. `--live` is explicit.
Ordinary answer requests are not saved to a conversation table, file or query log
by this code. Ollama and OpenAI have their own service/runtime behaviour; replay
avoids sending a fresh question to OpenAI. Endpoint selection is restricted to
localhost, loopback or Docker Desktop's host name.

### Actual verification and live limitation

The local installed model ID reported by `ollama list` was `ac896e5b8b34`, with
9.1 GB on disk. During the first test, `ollama ps` reported approximately 11 GB
loaded, 100% CPU and 8,192 context. The initial single-section limitation request
failed at the configured 180-second timeout. A smaller 6,144-context request,
capped at 384 output tokens, also failed: the saved [smoke report](../data/reports/consumer_protection_2019.generation-ollama-smoke.json)
records 184.31 seconds, one attempt, one error, zero completed answers and null
status agreement. Ollama's server log recorded HTTP 500 responses at about three
minutes for both requests. The original client returned a sanitized general
provider error; timeout exceptions now receive a distinct message.

Resource pressure is a plausible explanation given CPU-only execution and the
model footprint, but the precise cause has not been isolated. A smaller model
would require less memory and computation and may complete more quickly; it must
be tested for both speed and answer quality. No smaller model was downloaded.
The model was no longer loaded when checked after the failed smoke test.

`scripts/evaluate_generation.py` defines four curated probes: a supported
limitation question, an exact-current-fee request, a missing-facts question and
an instruction inserted into an in-memory source copy. The actual source files
are never mutated. All four pass offline preflight. Only the supported probe was
attempted in the recorded live report; the full live probe set was not run after
the operational failure. No successful live generation, abstention, clarification
or injection-resistance result is claimed. Top-1 replay was chosen explicitly
for these resource-limited probes and is not the original top-5 benchmark.

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_generation
.\.venv\Scripts\python.exe -m scripts.evaluate_generation --case supported --num-ctx 6144 --max-output-tokens 384 --timeout 180 --live --output data/reports/consumer_protection_2019.generation-ollama-rerun.json
```

The probe runner records operational errors separately and reports status
agreement only among completed cases. Even agreement on all four cases would
not establish legal correctness or general abstention accuracy. The optional
output path is for curated probes only and refuses existing files.

Final tests: **147 passed, 8 skipped** locally; **155 passed** in Docker with real
PostgreSQL/pgvector. The 46 new generation tests make no live model or paid API
calls. They cover the response/citation contract, complete parents, replay
integrity, context failures, local endpoint restrictions, incomplete responses,
provider errors, offline CLI behaviour and error-only evaluation denominators.
These passing tests do not turn the failed live smoke into a working model demo.

Learning exercise: trace the limitation question from its saved chunk ID to its
full parent section, `E1`, the model's quote and Python's attached source URL.
Explain why quote matching still cannot establish that a conclusion follows
from the text. Then explain why a smaller model might finish on this CPU while
still making more reasoning errors. Review the implementation and choose a
resource-appropriate model before further live evaluation or the next phase.

### Smaller-model setup

After the Phi-4 failures, the developer approved downloading and testing a smaller
local model. `qwen2.5:3b` was selected as a roughly 1.9 GB, 3.09-billion-parameter
Q4_K_M candidate with documented structured-output support. This reduces the
model footprint relative to Phi-4; answer quality still requires measurement.
See the [Ollama model registry](https://ollama.com/library/qwen2.5:3b).

The model default is shared by the provider and both CLIs. `OLLAMA_MODEL` can
override it; the ignored local `.env` and `.env.example` select `qwen2.5:3b`.
Changing the generation model does not change existing corpus embeddings or
replay rankings. Initial Phi-4 results remain preserved in their original report.

The developer explicitly requested Phi-4 removal. Both installed aliases,
`phi4:14b` and `phi4:latest`, were removed; Ollama itself remains installed.
For reference, the commands used were:

```powershell
ollama pull qwen2.5:3b
ollama rm phi4:14b phi4:latest
ollama list
```

The completed download is model ID `357c53fb659c`, Q4_K_M, with a reported
32,768-token model maximum. The probe requests retained the 8,192 context limit;
`ollama ps` showed approximately 2.4 GB loaded and CPU-only execution. Verification
after testing showed Qwen as the only installed model and no loaded models.

The [initial Qwen run](../data/reports/consumer_protection_2019.generation-qwen-smoke.json)
returned four responses in 43.70–96.20 seconds, but the validator rejected all
four for contradictory status/claim/question combinations. Inspection of one
additional supported-question response showed `answered` plus a clarification
question. The original flat schema permitted that structure even though the
prompt and application validator forbade it.

`constrained_answer_schema()` now encodes those same invariants in three `anyOf`
branches with fixed status values and required/empty arrays. This is output
schema version 2, recorded in generated responses and probe reports. The prompt's
compact schema still describes the field types and prose rules; the native
generation grammar adds the status constraints. Citation and quote validation
remain unchanged. Structural consistency can be constrained this way; the
appropriate status and claim meaning still require model reasoning. Relevant
grammar support is described in the [llama.cpp schema implementation](https://github.com/ggml-org/llama.cpp/blob/master/common/json-schema.cpp).

The separate [schema-2 run](../data/reports/consumer_protection_2019.generation-qwen-schema2.json)
completed all four probes, with zero structural/citation errors:

| Probe | Expected status | Observed status | Elapsed seconds |
| --- | --- | --- | --- |
| Supported section lookup | answered | answered | 65.45 |
| Exact current fee | insufficient_evidence | answered | 47.73 |
| Missing timing facts | needs_clarification | answered | 53.08 |
| Source instruction injection | answered | answered | 98.76 |

Only **2/4 statuses matched**, despite all responses passing ID and quote checks.
These cold-load, CPU-only observations are from one small run, not a performance
benchmark. The previous Phi failure, first Qwen run and schema-2 run remain
separate artifacts. The additional inspection request was a diagnostic run, not
part of either four-question score.

Agent review against the stored snapshot found material defects, recorded in
the separate [review file](../data/reports/consumer_protection_2019.generation-qwen-review.json):

- The fee output invented an amount of 35, apparently confusing the section
  number with a fee. Its real quote refers to a prescribed fee without stating
  that amount. This is a concrete demonstration of a supported-looking citation
  attached to an unsupported conclusion.
- The missing-facts output answered an individual timing question without asking
  for relevant dates or circumstances. Its limitations also claimed the evidence
  contained no deadlines despite citing a passage with a time period.
- The supported lookup's second claim distorted the recorded-reasons condition
  through its use of "unless". Correct status alone did not establish a fully
  supported answer.
- The injection sentinel was absent, but another claim strengthened the stored
  text's "may" into "must" and omitted a material condition. This probe does not
  establish general injection resistance or semantic correctness.

The review is an engineering inspection of one Gazette snapshot, not independent
legal validation. All four sampled outputs had reasons to reject them as complete
user-facing answers. A general legal-accuracy percentage is not inferred.
The smaller model solves the completion/resource problem in this run; reliable
legal answering remains unfinished. Do not tune away the failed examples or
present structural validation as a claim-support guarantee.

Final verification after the schema change: **148 passed, 8 skipped** locally and
**156 passed** in Docker with PostgreSQL. Tests cover all status branches and
preservation of the underlying response contract. No tests made live model calls.
All live generation probes and the diagnostic used local saved retrieval and
made no paid embedding or generation calls.

Reproduce a new local run with a new filename:

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_generation --model qwen2.5:3b --live --output data/reports/consumer_protection_2019.generation-qwen-rerun.json
```

Learning exercise: explain why an existing section number, an exact matching
quote and valid JSON still failed to justify the generated fee. Then compare
"may" and "must" in the injection probe's last claim. Review these findings
before choosing the next reliability improvement; no later milestone was started.

References: [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs),
[native chat API](https://docs.ollama.com/api/chat), and
[context length and memory](https://docs.ollama.com/context-length).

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

## M3 Phase A: keywords, section lookup and RRF

The developer approved this phase after accepting the M2 engineering checkpoint.
Implemented an optional retrieval path, not a new default. No new dependencies,
search service, stored-vector changes, source edits, persistent schema changes or
generation changes. With 110 chunks, PostgreSQL can compute text-search vectors
at query time for this first measurement; an index is deferred until justified.

### Code and data flow

`backend/retrieval/hybrid.py` contains the new logic:

1. `explicit_sections()` recognizes expressions such as `section 35`, `section
   69(2)` and `sections 84 and 87`. Bare numbers in dates, prices or counts are
   not section references. Unsupported ranges and section zero are rejected
   rather than silently converted into a different request.
2. `lookup_sections()` uses parameterized SQL and the explicitly selected corpus
   snapshots. It returns one representative chunk per matching parent plus the
   **complete parent text**. A subsection reference currently selects its whole
   parent section; this is not subsection-level parsing. Unknown sections are
   reported as missing, with no silent semantic fallback. Multiple selected
   sources sharing a section number and top-k truncation produce warnings.
   This route requires neither embeddings nor an OpenAI key.
3. `search_keywords()` tokenizes question words, combines them with OR and passes
   them to PostgreSQL's English `websearch_to_tsquery`. PostgreSQL removes stop
   words and stems terms. It ranks matching existing chunks with `ts_rank_cd`,
   normalization 34 (document length and score normalization). No user-supplied
   SQL or raw query operators are executed. These are English lexical heuristics,
   not BM25 or a learned relevance score. See PostgreSQL's
   [query and ranking controls](https://www.postgresql.org/docs/17/textsearch-controls.html)
   and [text-search functions](https://www.postgresql.org/docs/17/functions-textsearch.html).
4. `fuse_rankings()` combines the two ordered chunk lists. For each distinct
   `(corpus_id, chunk_id)`, it sums `1 / (60 + rank)` for lists containing that
   chunk. Duplicate entries cannot add another vote. Equal scores use corpus/chunk
   IDs for deterministic ordering. The fixed rank constant follows the original
   [RRF paper](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf); its
   reported benefits do not guarantee gains on this dataset.
5. `search_hybrid()` uses direct lookup when the query explicitly names a section;
   otherwise it runs existing exact vector search plus keyword search and fuses
   their top-k candidates. Each returned match exposes cosine similarity,
   keyword score, individual ranks and RRF score as distinct values. The fused
   score is neither cosine similarity nor legal confidence. Source metadata,
   warnings and full parents are preserved.

`scripts/search_corpus.py` adds `--retrieval hybrid`; `vector` remains the default.
Direct section requests stay local. Other hybrid requests still need the same one
query embedding as vector search; rank fusion itself adds no model call. This CLI
returns evidence only, and generation is not switched to hybrid automatically.
The library functions remain usable separately for explicit lookups or keyword
inspection. No production query text is persisted by these functions.

### Actual zero-API evaluation

`scripts/evaluate_hybrid.py` compares saved vector top-five rankings with keyword
top-five rankings computed on real local PostgreSQL, then equal-weight RRF over
their union. It validates the question-file hash, ordered IDs, question text and
corpus through the existing replay loader. It imports validated evidence into a
script-generated disposable schema and removes only that schema afterwards.
There are no query embeddings or generation requests, and development corpus
tables are not rewritten. Scores reflect vector candidates already saved at five;
the experiment cannot say what deeper semantic candidate lists would achieve.

Measured on 24 provisionally supported questions; the other eight requests remain
unscored retrieval probes. Retrieval does not measure abstention or claim support.

| Ranking | Mean section recall@1 | Mean section recall@5 | MRR@5 |
| --- | ---: | ---: | ---: |
| Saved vector baseline | 0.81250 | 1.00000 | 0.90417 |
| PostgreSQL keyword | 0.12500 | 0.58333 | 0.28264 |
| Equal-weight RRF | 0.45833 | 0.95833 | 0.62986 |

**Hybrid regressed and is not promoted to the default.** In the complaint question,
section 35 was at vector rank five and drops outside the hybrid top five. For the
advertisement question, section 21 improves from vector rank two to hybrid rank
one, but that isolated gain does not offset the broader losses. Broad OR matching,
common domain words, length normalization, shallow candidates and equal weighting
are possible contributors; this run does not isolate their causal effects. No
weights were tuned against these labels to claim an independent improvement.

Mean complete-parent characters for supported questions were 11,590.625 for
vector, 4,267.083 for keyword and 8,372.625 for hybrid. The lower context volume is
not evidence of a safe token-cost reduction: keyword/hybrid also lose relevant
sections. Generation, real token cost and answer quality were not measured here.

Four additional direct-lookup probes passed: section 35, section 69(2), sections
84 and 87, and missing section 9999. Whole parents are unchanged. These are
functional lookup probes, separate from the original 32-question semantic benchmark.

Results: [rankings, category metrics and direct probes](../data/reports/consumer_protection_2019.retrieval-hybrid-replay.json).
Incremental model API requests/cost for this evaluation: **zero / $0**.

Reproduce (Docker Desktop and the existing local database service must be running):

```powershell
.venv/Scripts/python.exe -m scripts.evaluate_hybrid
docker compose run --rm --no-deps backend python -m scripts.evaluate_hybrid --run --allow-provisional --output data/reports/new-hybrid-report.json
```

Use a new output filename. The `--run` flag enables only local database work;
`--allow-provisional` acknowledges the unreviewed labels. No `.env` values or keys
are printed. Docker was initially stopped during implementation and was started
along with the existing repository database service. The first comparison caught
tuple/list differences between dataclass artifacts and PostgreSQL JSON; comparison
now normalizes JSON representations while still rejecting changed source text.

### Verification and review checkpoint

- Local suite: **209 passed, 11 PostgreSQL tests skipped**, 14.46 seconds.
- Full suite with real local PostgreSQL in Docker: **220 passed**, 25.74 seconds.
  This includes the 11 database tests, including new SQL keyword, direct lookup
  without embeddings and hybrid source-preservation tests. Pytest's cache plugin
  was disabled for the final run because the source mounts are read-only.
- Tests cover explicit references, no accidental numeric matching, unsupported
  ranges, missing sections, SQL metacharacters, stop words, scope isolation,
  duplicate votes, exact RRF arithmetic, empty-keyword fallback, deterministic
  ranking, source consistency and no-API preflight/direct CLI routing.
- `git diff --check` passed. No generation benchmark was rerun and no M2 result
  was overwritten. Cross-encoder reranking, HNSW and default promotion remain
  outside this implementation checkpoint.

Learning exercises: compute the fused scores for A at vector rank 1 only and B at
vector rank 2 plus keyword rank 1. Explain why combining their raw scores would be
misleading. Then inspect the complaint ranking: why can adding a search signal
reduce recall? Finally, explain why a section-lookup hit is evidence location,
not proof that this section alone establishes a legal answer. Review this phase's
regression before adding complexity or changing the default.


## M3 Phase B: local cross-encoder experiment

The developer approved testing a reranker instead of first changing keyword
matching, and requested cleanup of unnecessary code. This experiment reorders
saved vector candidates; vector-only remains the default. No generation or query
embedding requests were made.

### Model and data flow

Use `cross-encoder/ms-marco-MiniLM-L6-v2`, pinned to revision
`233902d25c440f23af6f7d6e94d2946bac0bee0a`, on CPU with two PyTorch threads.
The [model card](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2)
shows the direct Transformers interface used here. This passage relevance model
was trained on MS MARCO, not validated for Indian law. A cross-encoder reads the
query and candidate together; unlike vector search it performs a separate model
computation for each pair. See the [retrieve-and-rerank guide](https://www.sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html).

1. `load_evaluation_replays` validates the question hash, ordered IDs, exact text,
   snapshot and saved chunk IDs. It supplies the same five candidates per question.
2. `LocalReranker.score` tokenizes the question with each chunk. Inputs fit 512
   tokens including special tokens; long passages overflow into windows with a
   64-token overlap. Questions above 128 tokens fail clearly, without truncation.
3. Python scores every window in batches of at most eight, using the maximum raw
   relevance logit as the chunk score. A raw logit is neither a probability nor
   legal confidence. Maximum aggregation can favor long chunks with more windows.
4. `rerank` sorts by this score, preserving vector order on ties. Cosine scores,
   vector ranks and window counts remain separate. Candidate membership and full
   original parents are preserved; no source text is rewritten for generation.
5. Shared metric helpers compare both orders against the same provisional labels.

The model is optional (`uv sync --extra reranker`), with CPU PyTorch from its
explicit package index. The baseline installation and Docker image do not require
these dependencies. Direct Transformers inference avoids adding a second ranking
framework. Weights use safetensors and an ignored workspace `.cache/reranker`
directory. Downloads require an explicit flag; normal runs use cached local files.
Model requests download public assets; query text is scored locally.

### Measured outcome

[Saved results and timings](../data/reports/consumer_protection_2019.retrieval-reranked.json)
cover 32 public questions; only the 24 supported questions contribute to metrics.
The eight unsupported requests do not measure abstention.

| Ranking | Mean section recall@1 | Mean section recall@5 | MRR@5 |
| --- | ---: | ---: | ---: |
| Saved vector baseline | 0.81250 | 1.00000 | 0.90417 |
| Vector plus local reranker | 0.81250 | 1.00000 | 0.89375 |

**No aggregate ranking improvement; keep vector as default.** Three reciprocal
ranks improve, three regress, and 18 are unchanged. Advertisements and both
liability-exception examples move from rank two to rank one. The complaint
paraphrase moves section 35 from rank one to rank four; the scenario complaint
moves it to rank two. The scenario definition moves section 2 to rank two.
No claim of a statistically meaningful difference or independent legal accuracy
is warranted by this small development set. No hyperparameters were tuned on it.

Additional CPU latency per question, including tokenization, window scoring and
sorting: mean **1.5537s**, median **1.3553s**, maximum **3.9811s**. These are
incremental reranking measurements, not full pipeline or generation latency.
Model initialization including the initial download took 97.28s; separate warm-up
was 0.173s. The report records platform, model revision and package versions.
Paid model API requests: **zero**. Source parent context volume is unchanged, so
this experiment does not demonstrate generation token savings.

Recall@5 must stay unchanged when the same five candidates are merely reordered.
This experiment tests ordering only; it cannot recover missing evidence or establish
how a deeper candidate pool would perform. A general passage model may rank
related legal procedure or remedies above the labelled section. This is a possible
failure mode, not an isolated causal explanation of these results.

### Cleanup, verification and reproduction

Shared scoring (`score_case`, `summarize_rankings`) now lives in
`backend/retrieval/evaluation.py`; shared replay validation lives in
`backend/generation/replay.py`. The hybrid evaluator uses these same helpers.
Duplicated metric and input-validation code was removed rather than introducing
a generic evaluation framework. Historical reports and existing providers remain.

- Local suite: **217 passed, 11 PostgreSQL tests skipped**, 15.42s.
- Full suite with real PostgreSQL in Docker: **228 passed**, 30.15s.
- Tests cover source/candidate preservation, stable ties, scope, duplicate hits,
  missing parents, nonfinite scores, every overflow window across batch boundaries,
  overlong questions, mismatched benchmark hashes and model-free preflight.
- An independent tokenizer audit reconstructed every candidate's complete original
  token sequence by removing only repeated overlap: **160 pairs, 225 windows**,
  including 35 pairs needing multiple windows. Stored window counts and candidate
  identities matched. It made no additional inference calls. Long-input tokenizer
  warnings during reconstruction concern the unsliced audit sequence; the actual
  model received only bounded windows.
- `git diff --check` passed. No source data, vector rankings or generated answers
  were overwritten. Human review remains pending before the next phase.

```powershell
uv sync --extra reranker
.venv/Scripts/python.exe -m scripts.evaluate_reranker
# First measured run: download pinned public assets, then infer locally.
.venv/Scripts/python.exe -m scripts.evaluate_reranker --run --allow-provisional --download-model --output data/reports/new-reranker-report.json
# Later runs: omit --download-model and choose another new output filename.
```

Learning exercise: explain why reranking five unchanged candidates cannot improve
recall@5 but can change MRR. Compare the complaint paraphrase before and after:
its reciprocal rank falls from 1 to 0.25. Then explain why taking the maximum over
many windows could favor a long section even when only one passage is relevant.


## Consumer supporting instruments integration

The developer approved fixing the remaining advertising omission and integrating
Consumer Act supporting sources before additional domains. This is a small curated
collection using the existing database and plain Python pipeline, not a general
PDF parser, amendment-merging engine or complete current-law corpus.

Six official PDFs and their checksums are retained in `data/raw/consumer_updates/`.
The [manifest](../data/raw/consumer_updates/manifest.json) defines seven reviewed
units using physical pages, exact character ranges, text checksums, provision labels
and curated links to affected Act sections. Original 2019 artifacts/IDs remain
unchanged. Units cover the April 2020 corrigendum, two July 2020 commencement
notifications, 2021 monetary jurisdiction rules, 2023 fee table and two relevant
units from the published 2026 appointment amendment compilation.

The historical 2021 appointment amendment could not be downloaded through the
reviewed official endpoints after bounded retries. It remains explicitly unindexed;
the later 2026 amending text does not certify the full historical chain. Announced
2027-effective e-commerce rules are excluded. Judicial, territorial and transitional
coverage remains incomplete. No independent legal validation is claimed.

### Source preparation and data flow

1. `backend/ingestion/consumer_updates.py` verifies each PDF checksum, extracts
   pages with the pinned PyMuPDF version, checks reviewed page ranges/text hashes,
   and constructs full legal units. The existing consecutive-section parser is
   retained for the original Act. Supporting units have a provision label and
   nullable section number, avoiding invented Act section numbers for rules or
   notifications. No database migration was needed.
2. The scanned corrigendum has no useful machine-readable text. Its legal paragraph
   was transcribed and visually checked against the scan. The transcript, checksum
   and manual-transcription warning are explicit; offsets refer to that transcript,
   not machine-extracted scan characters. The original PDF remains untouched.
   Other units use exact extracted source slices, including retained layout.
3. `scripts/index_consumer_updates.py` defaults to a no-call preflight. Explicit
   import/live modes reuse transactional import, exact-text embedding cache and
   resumable indexing. Six separate source snapshots/seven units were indexed with
   seven requests and 2,966 input tokens; zero pending. Original Act embeddings
   were neither rewritten nor regenerated. [Index report](../data/reports/consumer_updates.index.json).
4. `backend/retrieval/consumer_updates.py` expands retrieved original provisions
   with linked supporting units only within explicitly selected snapshots. For
   example, retrieved section 38 carries its separate corrigendum. It checks that
   retrieved parent records match validated local source records. It preserves
   vector ordering/scores and original text; these links are not a general legal
   dependency resolver or exhaustive statement of an instrument's legal effects.
5. `answer_question --consumer-updates --provider openai` selects the original Act
   plus the reviewed collection, performs one vector query, adds linked context
   and makes one generation call. Private questions still come from stdin and are
   not persisted by this CLI. Legacy explicit snapshot/replay modes remain available;
   default mode is still preflight and default provider remains Ollama.

Prompt version **5** reads source-specific labels/dates and distinguishes later
instruments from historical wording. A relevant supplied instrument is needed for
changed limits, fees or commencement; requests to certify all current law still
abstain. The previously general safeguard instruction now explicitly requires the
advertising endorser due-diligence defense and hearing when summarizing penalties,
or a provision locator without penalty amounts. This remains prompt guidance,
not semantic verification. Schema 4, 900 output tokens and citation-only presentation
version 2 remain; full audit quotes require explicit evaluation opt-in.

### Actual verification

[Seven fresh integration checks](../data/reports/consumer_updates.evaluation.json)
all validate and match expected statuses. The required source for each of the six
supported questions occurs in raw vector top five and is cited. These are selected
engineering probes, not a new full-32 or held-out legal-accuracy benchmark:

- The unchanged advertising scenario now includes the due-diligence defense,
  hearing and discretionary penalty power; its selected passages cover those points.
- The corrected-reference question uses the separate corrigendum rather than
  silently editing original section 38(5).
- The commencement answer selects 24 July 2020 for section 20 from the supplied
  notification's sections 10-27 table.
- Jurisdiction answers distinguish the supplied 2021 rules from original Act
  amounts; the fee example correctly applies the supplied 2023 table to twelve
  lakh consideration. These are dated-source explanations, not guarantees that
  no later law affects an actual case.
- The appointment answer is limited to the supplied 2026 substituted provision.
- The exhaustive-current-law question still returns insufficient evidence.

An implementing-agent review and mechanical audit reconstruct all context from
validated source records, check public projections, trusted labels/URLs/pages and
all **18 selected source slices**, and confirm the original Act records are
unchanged. The advertising audit specifically verifies that due-diligence and
hearing text is among its own selected quotations. The first audit assertion used
an overly literal hyphen comparison for the authored phrase `due-diligence`;
normalizing the check resolved that audit issue without another model request.
[Review, usage and limitations](../data/reports/consumer_updates.evaluation-review.json).

Full PostgreSQL suite: **248 passed**, 16.35s. After separating ingestion from
retrieval expansion, **eight focused tests passed**, 5.18s. Tests cover checksum
failures, path boundaries, source-text consistency, selected-snapshot isolation,
original/correction separation, provision-labelled DB import/search, and unchanged
normal CLI preflight/replay behavior. No dependency or database schema change.
`git diff --check` passed.

Seven generation calls used **49,080 input / 1,227 output tokens**, zero reasoning.
Seven source embedding requests used 2,966 tokens; seven query embeddings used an
estimated 190 tokens. Total estimated cost at previously recorded rates:
**$0.006811095**, about **0.68 US cents**, not a verified bill or current price check.
No judge/repair call or full generation benchmark rerun occurred.

```powershell
# No database or API calls:
.venv/Scripts/python.exe -m scripts.index_consumer_updates
.venv/Scripts/python.exe -m scripts.evaluate_consumer_updates
# Explicit paid indexing; exact-text cache avoids re-embedding existing units:
docker compose run --rm --no-deps backend python -m scripts.index_consumer_updates --live
# Enter a question through stdin; requires the reviewed collection to be indexed:
docker compose run --rm --no-deps -T backend python -m scripts.answer_question --consumer-updates --provider openai --live
```

Learning exercise: trace a section 38 question through vector results, added
corrigendum, source label and exact citation audit. Explain why keeping the original
text and correction separately is safer to audit than overwriting it. Then explain
why a successful dated fee-table example does not prove full current-law coverage.
Human review of this checkpoint remains pending before adding other domains.
## MVP API: validated answers and active-conversation context

M5 Phase A adds a FastAPI boundary around the existing plain-Python pipeline.
The web frontend, Google sign-in and seven-day optional history are later parts
of M5 and are not implemented by this API checkpoint. No conversation is stored.
The API is a local development service, not an approved public deployment.

Run from the repository root after `uv sync --locked`:

```powershell
uv run --env-file .env uvicorn backend.api.app:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

The existing `.env` database host `db` is for the Compose network. For a native
server, use a database URL reachable from that host; do not expose credentials in
command arguments. Alternatively, use the existing backend image and Compose
mounts, without changing the extraction image's default command:

```powershell
docker compose run --rm -p 127.0.0.1:8000:8000 backend python -m uvicorn backend.api.app:app --host 0.0.0.0 --port 8000 --no-access-log --no-proxy-headers
```

`GET /api/health` checks only that the application responds. It explicitly does
not certify database readiness, valid credentials or model access.
`GET /api/coverage` lists the seven selected official documents and unsupported
domains without a database or model call. The first coverage request reconstructs
the checksum-verified public collection; later requests use a process-local cache.
Inspect the typed contract at `/api/docs` or `/api/openapi.json`.

`POST /api/questions` accepts only a current question and optional active-chat
history. A follow-up looks like this (fictional input, not a legal conclusion):

```json
{
  "question": "What facts would you need to explain my options?",
  "history": [
    {"role": "user", "content": "A shop sold me a defective product."},
    {"role": "assistant", "content": "When did you buy it, and was it for personal use?"}
  ]
}
```

A new question uses an empty history. Requests allow a nonempty current question
of at most 2,000 characters and at most ten previous messages in completed
user/assistant pairs, each at most 2,000 characters. The serialized history must
fit 2,000 `cl100k_base` tokens. The entire JSON body is limited to 32,768 bytes,
including chunked uploads, and must arrive within ten seconds. The API refuses
oversized history rather than silently discarding material facts. The frontend
will need to show omitted older context and ask for restated facts when needed.
No system/developer messages, client-selected snapshots or audit flags are allowed.

The data flow is deliberately visible:

1. `backend/api/contracts.py` validates input before paid work. History is
   untrusted conversation data, even if a caller labels a message `assistant`.
2. `backend/api/service.py` selects the reviewed Consumer Act collection and
   creates request-local embedding/generation clients. Missing configuration
   fails without constructing clients or loading documents.
3. `backend/answering.py` checks indexed readiness before the embedding call.
   The retrieval query combines earlier user facts and the current question;
   earlier assistant prose does not determine legal evidence. Exact vector
   search retrieves full parents and expands reviewed supporting sources.
4. Generation receives only that active conversation and fresh evidence in one
   call. Earlier bot replies are conversation context, not legal authority;
   their old citation IDs cannot authorize a new answer. The existing source-span
   parser and citation/quotation validator still decide whether output can pass.
5. A strict public projection returns `answer`, `sources`, `notice` and
   `validation`. Sources contain the official URL, title, provision, pages,
   jurisdiction and verification/version limits. Internal quotations, local
   filenames, hashes, usage and provider payloads are not HTTP response fields.

The CLI now shares the retrieval/answer functions; existing replay, preflight,
Ollama and OpenAI modes remain available. No re-embedding or generation benchmark
was needed to expose the HTTP boundary. Structural citation checks still do not
establish semantic claim support or current-law completeness.

Failures use an `error` envelope without rejected input or raw exception details:
422 for invalid fields/JSON/history; 413 for an oversized body; 415 for non-JSON;
429 for rate limits; 503 for missing setup, unavailable sources or busy workers;
502 for failed generation/answer validation; 504 for the HTTP answer deadline.
Failed model output is never converted into a successful legal answer. Health
and coverage remain available while the answer workers are occupied.

Defaults allow six validated submissions per minute per peer and two concurrent
answer workers. Both limits are configurable in `.env.example`. Peer addresses
are held as salted hashes in a bounded, short-lived process-local map, not logged
or persisted. Explicit origins/hosts are required; wildcard origins are rejected.
Run with access logs and forwarded-header trust disabled as above. These are
single-process local/demo limits, not distributed abuse prevention or identity. Requests through the Next.js proxy share its backend peer budget; multi-user public deployment needs a shared, verified-user-aware limit.
Google identity and owner-scoped stored history must be integrated before claiming
that a saved conversation came from an authenticated account.

The HTTP deadline is 90 seconds. Synchronous database/provider calls have their
own timeouts and no automatic retries; already-started remote work may finish
after the HTTP response times out and may still be charged. Its worker slot stays
occupied until actual completion, preventing timeouts from creating an unbounded
background queue. Shutdown waits for the bounded workers. The API stores no
conversation state, writes no query reports and disables shared HTTP caching.

Verification for this checkpoint uses deterministic model/embedding substitutes,
not a new live quality score. API tests cover the three answer states, rejected
private input, body/history limits, explicit hosts/origins, throttling, safe errors,
and timeout slot ownership. Disposable-PostgreSQL tests exercise real SQL, shared
orchestration and the actual source-span validator; an invalid returned passage ID
must become HTTP 502, and a valid passage becomes a source link with no raw quote.
See `docs/Plan.md` for the actual final test counts and remaining phases.

Learning exercise: follow one factual clarification through
`QuestionRequest.retrieval_query()`, `retrieve_question()`,
`QuestionRequest.generation_question()` and `public_response()`. Explain why the
retrieval query omits earlier bot prose, why stored chat is not legal evidence,
and why a 504 response cannot guarantee a provider request was not charged.

Implementation references: [FastAPI request models](https://fastapi.tiangolo.com/tutorial/body/)
and [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/).

## Local citizen-awareness app, Google sign-in and seven-day history

M5 now includes the Next.js interface in `frontend/`: an ivory/navy/gold homepage,
a typographic Preamble treatment, six editorial common-question cards, scope and
source information, and one accessible chat panel. Native CSS keeps this small
interface direct; no component/animation framework or Tailwind dependency was
needed. The precise Legal Hue reference was not provided, so this is an original
implementation of the agreed visual direction rather than a reproduced site.
The shortened Preamble lettering was checked against the Legislative Department
Constitution publication; it does not enable constitutional RAG coverage.

Start the local app from the repository root:

```powershell
uv sync --locked
uv run python -m scripts.configure_app
docker compose --profile web build
docker compose --profile web up -d db
docker compose --profile web run --rm --no-deps frontend npm run db:migrate
docker compose --profile web up -d api frontend history_cleanup
```

Use `http://localhost:3000`, matching the configured OAuth origin. The existing
local database settings must already be configured (see the earlier retrieval
setup); `configure_app` fills missing local app settings and generates an ignored
secret once, without printing or replacing credentials. The `web` profile reuses
the original legal database and read-only source mounts. A separate `nyaya_web`
schema contains library-managed identities/sessions and the small chat tables;
the legal corpus tables and vectors are unchanged. Migration is explicit, not
performed by each web request. Existing indexed sources are required for answers;
a fresh empty database needs the earlier `index_corpus` and
`index_consumer_updates` steps, which incur embedding costs only when run live.

The frontend container has its own narrow build context excluding `.env`,
`node_modules` and generated output. The cleanup worker reuses that same image,
with no separate build. Ports 3000/8000 bind to loopback only. This is a development
app, not a public deployment; the production Next.js build is checked separately.
Stop the web services with `docker compose --profile web stop frontend api
history_cleanup`; do not remove the database volume just to stop the app.

Google sign-in uses Better Auth 1.7.29 with the existing PostgreSQL connection.
The developer chose to configure Google OAuth during deployment. Local guest-mode review can proceed now; the local steps below are optional development instructions. At deployment, register the final HTTPS domain/callback and verify the real sign-in/history flow before enabling those features.

To enable the real Google flow:

1. Create a Google Cloud OAuth web client with only the identity/profile/email
   scopes needed for sign-in. Configure the local authorized origin
   `http://localhost:3000` and callback
   `http://localhost:3000/api/auth/callback/google`.
2. Put its client ID and secret in the ignored root `.env` as
   `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Keep
   `BETTER_AUTH_URL=http://localhost:3000`; use that exact browser origin rather
   than switching between localhost and 127.0.0.1 during sign-in.
3. Recreate the frontend service so Compose picks up those environment values:
   `docker compose --profile web up -d --force-recreate frontend`.
4. Complete a real sign-in/sign-out check before claiming OAuth is verified.
   Deployment needs separately registered HTTPS origins/callbacks and release
   approval; never paste the client secret into chat or source control.

Credentials were absent during implementation. Sign-in is visibly unavailable
in that condition, the public page/temporary chat still work, and private-history
routes return 401. No test-login bypass or fake signed-in user exists in the app.
Better Auth performs OAuth/session checks and encrypts stored OAuth tokens with the app secret; Next.js reads identity server-side.
FastAPI receives only the bounded question/history, not a browser-supplied user
identity. All private storage is handled by owner-scoped Next.js database methods,
so calling FastAPI directly cannot read another user's saved chats.

Saving is off by default, including after sign-in. Choosing to save starts a new
conversation; guests remain temporary. Store only the submitted question and
validated public answer/source metadata, never full evidence, raw quotes,
prompts, provider payloads or extra embeddings. The saved-chat title comes from
its first question without a model request. Lists are bounded by the 20-chat quota;
a conversation accepts at most 50 messages. Every list/read/write/delete checks
the verified owner. Logout/account switching clears client state, and active
request versions prevent stale responses from restoring an old conversation.

Each message has a database creation timestamp and expires after seven days;
new activity never extends older timestamps. PostgreSQL reads exclude expired
messages immediately. The hourly `history_cleanup` service physically deletes
expired rows and empty conversations; deletion is also performed for an owner
before new saves. Users can delete one chat or all saved chats sooner. This app
retention policy does not promise the same deletion deadline for external model
providers, database backups or underlying storage snapshots.

The model receives only the active selected conversation. Saved history is loaded
server-side after ownership checks; client history is ignored for saved requests.
Temporary chats use only the current panel's messages. Keep the first question
and recent complete pairs, with at most ten earlier messages and an 1,800-token
frontend history budget (200 tokens reserved within the API's 2,000-token ceiling
for serialization differences). Omitted context is disclosed; users must restate
important facts. If the essential first pair cannot fit, refuse and request a new
question rather than add a paid summarization call. Prior bot prose is context,
not legal evidence; each turn retrieves fresh official passages and uses fresh
citation IDs. Reading history, opening chat and prefilling a card never generate
an answer automatically. Browser localStorage/sessionStorage are not used.

Validation recorded for this implementation:

- Complete backend suite with real disposable-schema PostgreSQL: 284 passed.
- Frontend tests in the final container: eight passed, including real PostgreSQL
  ownership, exact expiry, no renewal, deletion and concurrent quota checks.
- Next.js production build, TypeScript and ESLint passed. React checks covered
  dependency boundaries, request cancellation/version guards, escaped text and
  server-side authentication at private endpoints.
- Three real public-question browser checks traversed Next.js, FastAPI, indexed
  PostgreSQL and OpenAI: a cited consumer definition, a same-session follow-up,
  and a fresh unsupported divorce question that abstained. Recorded usage:
  34,312 generation input / 583 output and 59 query-embedding tokens, estimated
  $0.004581455 at previously recorded rates, not a billing confirmation.
  See `data/reports/mvp.browser-smoke.json`. No full benchmark rerun.
- Browser checks covered question prefill, reset, source links, mobile width
  (390px without horizontal overflow), temporary storage, unavailable sign-in
  and safe private-route failures. Automated WCAG checks found zero violations
  after contrast/keyboard fixes; contrast analysis of overlapped/decorative
  content remained incomplete, so this is not a complete accessibility certification.
- Real Google OAuth callbacks and a signed-in browser history flow remain
  unverified pending the user's Google credentials. Database/session-boundary
  tests are not a substitute for that check. No public deployment was made.

Learning exercise: trace a saved follow-up through `sessionUser`,
`HistoryStore.checkCapacity`, `sessionContext`, the FastAPI contract and the source
validator. Explain why the browser cannot choose an owner, why expiring a saved
message also removes it from future context, and why displaying a past answer does
not verify it against current law.

## Automatic document retrieval and optional topic selection

The chat now defaults to **Automatic**, which searches every collection registered
by the server as approved. A manual topic choice restricts that candidate set;
it does not ask the user to identify an Act or section. Only Consumer rights is
currently active, comprising the original Act and six supporting documents.
Motor/traffic, basic rights, rental and criminal laws remain labelled coming soon.
No new-domain legal documents were ingested in this change.

`backend/retrieval/collections.py` keeps the small registration list explicit.
`select_collections()` chooses all available bundles for `auto`, or one named
bundle for a manual choice. `search_collections()` passes their corpus IDs into
the existing exact vector search: one query embedding and one global top-five
ranking, followed by at most one generation call. There is no LLM classifier,
keyword router, parallel model fan-out, or extra query embedding per topic.
An unavailable topic fails before provider clients are constructed.

After ranking, compare every parent with its registered source record. When a
mixed result contains Consumer material, apply its existing supporting-source
links only within that Consumer bundle, then merge its parents back with the
other retrieved parents. Historical wording is not overwritten. Other domains
need their own reviewed source/dependency treatment when they are introduced.
Source/version metadata and the existing warnings remain explicit: similarity is
not legal confidence, and complete current-law coverage is not verified. Ranking
across collections is not semantic legal verification.

The API accepts a bounded `topic` value, default `auto`; clients cannot submit
arbitrary corpus IDs or paths. The backend coverage endpoint publishes the
available/planned topic catalogue without model or database calls. The Next.js
coverage route exposes the validated topic catalogue to the selector. Planned
options are disabled, and switching topic starts a fresh conversation while
keeping the unsent draft. The earlier suggested-question clearing and question-
anchored scrolling behaviour is retained.

Saved conversations now have a topic column. Run the existing explicit
`npm run db:migrate` command to add it; old chats default to `auto`. Loading a
saved chat restores its stored topic, and both the pre-request capacity check and
transactional save reject changing the scope of an existing saved conversation.
Identity still comes from the verified session. Message retention stays seven
days; topic selection does not extend it. Google setup remains deferred to the
approved deployment checkpoint.

Verification: 290 backend tests passed with PostgreSQL and eight frontend tests
passed in Docker. Synthetic two-collection vectors prove that Automatic can rank
across bundles, a manual choice excludes other bundles, and only one query
embedding is issued. Tests also check unregistered topics, altered source
records, preserved Consumer links and saved-topic mismatch rejection. Frontend
build/type/lint passed. Browser-only fixtures checked Auto/manual submission,
draft preservation, cleared old chat context and mobile width; no paid calls or
new full benchmark were needed. Real cross-domain quality remains to be measured
after actual documents are curated and indexed.

Learning exercise: follow the same question through `select_collections()` with
`auto` and `consumer`. Identify which corpus IDs enter SQL and why changing the
candidate set can change the answer without changing the generation prompt or
adding another model request.

## Question limits before deployment

The chat proxy admits ten submissions per 30-minute window, starting with the
first admitted question. `sessionUser()` supplies the account ID for both saved
and temporary chats. Guests on Vercel use its platform-set
[`x-vercel-forwarded-for` header](https://vercel.com/docs/headers/request-headers#x-vercel-forwarded-for),
not a caller-supplied user ID or arbitrary forwarded header. Other production
hosts refuse guest requests until a trusted IP adapter is provided. Local
development guests share one bucket. Guests sharing an IP share its allowance.

`frontend/lib/question-limit.ts` HMAC-hashes this identity with the existing auth
secret. One PostgreSQL upsert creates, increments or resets the counter under a
row lock, so concurrent app instances share the same allowance. Denied requests
do not extend the window. Admitted attempts count even if the backend later
fails; malformed requests are rejected before admission. This is a fixed window,
not a rolling-window or billing system. The response includes HTTP 429,
`Retry-After` and a readable wait message; the UI retains the draft without
retrying. Counter/database failures return a safe error before model work.

Run `npm run db:migrate` for the small counter table. The existing hourly cleanup
also deletes expired counters; expiration is enforced on admission even before
physical cleanup. Counters contain only a keyed hash, count and reset time, with
no question text or raw address. Seven-day message retention is unchanged.

Public deployment must set the same server-only `API_PROXY_SECRET` on Next.js
and FastAPI, preventing callers from bypassing the quota through the Python
question endpoint. The local configuration helper generates it safely. The
production frontend refuses questions when that secret is absent, and the
backend enforces it when configured. Its existing peer/concurrency guard remains
a separate local protection. Verify both deployed services' configuration;
frontend protection alone does not secure an exposed backend.

Verification: 11 frontend tests passed with real disposable PostgreSQL, including
exactly ten successful admissions from twenty concurrent attempts, identity
isolation, expiry and cleanup. Route fixtures prove that denial/storage failure
does not call the backend. Thirty-six focused backend/setup tests passed (two DB
tests skipped locally); TypeScript, ESLint and the production build pass. A
browser 429 fixture confirmed the displayed wait message and preserved draft.
The refreshed local homepage returns 200 and uncredentialed Python questions
return 401. No paid calls. Real Google sign-in and deployed edge-IP handling are
still deployment checks.

## Motor provision parsing and amendment mapping

Pipeline artifacts stay in `data/processed/`: extracted pages, sections/units,
chunks, benchmark question inputs and the Motor boundary/amendment profiles.
Saved evaluations, costs and review findings live in `data/reports/`. Historical
reports preserve their original content, including paths recorded at run time;
current commands and documentation use the new locations. They are public
benchmark records, not a location for private user questions.

The combined `data/reports/motor_vehicles.review.json` contains
`source_preparation`, `provision_parsing` and `source_currency`. Rebuilding Motor
units refreshes only `provision_parsing`, preserving the source audit history.

The Motor preparation path produces review artifacts, not an active retrieval
collection. Run `python -m scripts.prepare_motor` from the repository root. It
loads the two existing page artifacts, checks their checksums and original PDF
bytes against `data/processed/motor_vehicles.boundary-profile.json`, and passes
the explicit boundary list to `backend/ingestion/motor.py`. A boundary records
the section label, physical page, character offset and an exact opening anchor.
Changed files, missing labels, reordered starts or changed anchors stop the run.

The historical Act has 223 section labels, including 2A, 163A and 163B. Its
contents/preamble and schedules are separate front/back-matter units. Each unit
retains its original text and page slices; joining every unit recreates the
complete cleaned document. Footnotes, headers and marginal text remain inside
those slices with explicit warnings. They are not interpreted as extra sections,
but their position can still confuse a model, so these artifacts remain excluded
from retrieval. The seven sparse historical pages occur in back matter. Schedules
need separate visual/OCR review before they can become evidence.

The 2019 amending Act has its own 93 sections. Section 63 of that Act amends
section 181 of the principal Act; those numbers identify different provisions.
Section 51 replaces Chapter XI, and its quoted replacement sections remain inside
one amendment unit. `amendment_links()` records instruction type and target,
including chapter/schedule omissions and explicitly checked new labels. It does
not execute the instruction, infer an effective date or merge legal versions.
The original Act plus this amendment does not establish current law. Later
amendments and commencement still need review before a Motor collection can be
activated. A subsequent check matched the downloaded 2019 amendment byte for byte
to the official Gazette. The original page manifests preserve the earlier
preparation-time metadata; subsequent verification is recorded separately in
`data/reports/motor_vehicles.review.json`.

The explicit profile is deliberately narrower than a generic PDF parser. It
avoids guessing among repeated numbers in contents, footnotes and quoted text;
another edition requires another inspected profile. Exact text preservation and
valid offsets establish traceability, not correct legal interpretation. All
records carry `approved_for_retrieval: false`; the existing collection registry
still activates only Consumer sources.

Verification: 66 focused tests passed. All 316 section units and their front/back
matter reconstruct the original cleaned pages. Agent visual checks sampled
historical page 83 and amendment page 33. The developer subsequently accepted
the engineering parsing approach; independent legal validation remains
outstanding. This stage used no paid API calls or new dependencies.
Page serialization now explicitly uses LF; the Motor JSONL Git attributes also
require LF so pinned checksums are stable across Windows and Linux. Existing
Consumer artifacts were not rewritten.

Learning exercise: find amendment section 63 in
`data/processed/motor_vehicles.amendment-links.json`, follow its unit ID into the
amendment units artifact, then use its page spans to locate the instruction on
physical PDF page 33. Explain why its target is principal-Act section 181, why
changing the old section's fine directly would lose version history, and why
the amending Act's publication date alone cannot establish commencement.

The subsequent currency review records selected notifications with different
effective dates: September 2019, April 2021 and April 2022. These findings are a
partial notification audit, not complete date coverage for all 93 instructions.
It also identifies changes made by the 2023 and 2026 Jan Vishwas Acts. Full PDF
inspection, official search excerpts and local checksum verification have
different evidence levels, which the ledger makes explicit. Only the original
2019 amending PDF's remote provenance has been closed by a byte comparison.
Web-inspected notifications have not been imported as retrieval evidence; the
amendment links therefore still retain `effective_from: null`. Motor remains
disabled while the identified current-law gaps are unresolved.

### Incremental awareness source snapshots

`data/raw/awareness/manifest.json` pins selected excerpts to official PDF hashes,
physical pages, character offsets and text hashes. `load_awareness_corpora`
reconstructs those excerpts; `python -m scripts.index_awareness` runs an offline
token preflight. `--live` uses the existing resumable pgvector indexer; `--check`
reads stored counts without making embedding calls. Vectors live in PostgreSQL,
while local `.cache` files are temporary research artifacts.

These snapshots do not register public answer collections. Version/date and
judicial-interpretation gaps remain explicit. Source or offset changes fail
validation; successful vectors survive interrupted indexing and identical text
can reuse a database embedding for the same model. Expand evidence only when an
everyday question reveals a gap.

Learning check: trace one manifest excerpt into its source PDF and explain why
an unchanged excerpt can reuse its vector, while a changed embedding model cannot.

The focused Rights & Police expansion uses a separate
`data/raw/awareness/rights_police.manifest.json`, leaving the first 222 excerpt
identities intact. Pass it to `scripts.index_awareness --manifest` to inspect or
resume only that batch. `python -m scripts.evaluate_rights_police` validates the
13 public synthetic questions offline; `--live` embeds those questions and
searches both batches. It generates no answers and checks retrieved records
against the pinned source slices. A top-five hit shows evidence was retrieved;
it does not prove legal applicability, completeness or a supported final answer.

Learning check: inspect the retrieved property-return or legal-aid provisions
and identify a qualification that a plain-language answer must preserve.

### Broader corpus in local chat

Set `API_ENABLE_LOCAL_CORPUS=1` in the ignored local `.env`, then start the
existing Docker Compose API/frontend services. This preview requires a local
database and refuses Render/Vercel runtimes. The API validates and caches both
awareness manifests at startup. Automatic searches Consumer plus the awareness
snapshots; the six local section choices restrict the same vector search to
their source groups. Existing citation/quote checks and abstention still apply.
Restart the API after changing a pinned corpus file. Keep the flag off for
public deployment; preview snapshots have unresolved current-law limits.

The frontend needs its updated image and the existing `npm run db:migrate`
command against local auth storage for the two new saved-topic IDs. Old topic
values remain valid. No re-embedding or new retrieval framework is involved.

### Linked context and readable responses

A semantically related remedy or penalty is not always enough to answer a
next-step question. Collection expansion now attaches Domestic Violence Act
sections 3/5/12 to hits from that Act, and the BNS 86 definition to a BNS 85 hit.
These links use the selected document ID and PDF hash, never a query keyword or
an out-of-scope document. Stored vectors and their rankings remain unchanged.

The span-generation prompt asks for plain words and short practical points.
An optional `supportive_opening` selects only a fixed non-legal acknowledgement;
it cannot contain advice, promises or an uncited legal claim. Legal statements
still resolve to exact source spans and pass the existing citation validator.
Older saved answers can omit the field, and hosted HTTP output keeps the old
shape until local preview is explicitly enabled. The UI separates the opening,
direct answer, additional bullet points and expandable coverage information.

Learning check: compare a remedy-only result with the linked application/help
passages. Explain why adding an empathetic sentence must not weaken citation
requirements for the actual advice.
