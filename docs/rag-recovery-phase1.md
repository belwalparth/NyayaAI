# RAG recovery - Phase 1 diagnostic checkpoint

Date: 2026-12-11. Branch: `rag-recovery`, isolated worktree based on
`900d6e2df67ac137e704f4a58e5c1df3419dd87b`.

Feature development is frozen. No application, corpus, embedding, prompt, model,
context rule or deployment configuration was changed. Phase 2 has not run.

## Main findings

The first demonstrated evidence losses are candidate cutoff and final top-five
selection. No expected target was lost by parent deduplication, expansion,
evidence construction, source-span construction or API projection in these runs.

The latest everyday suite reproduces its previous result exactly: **12/14**
annotated targets reach generation, with the same two misses. All 14 targets are
in the top 20, but only 12 survive final selection. The current cross-domain suite
retains 9 of 17 annotated target groups; one of the 17 is deliberately excluded
by jurisdiction policy, leaving 16 eligible groups. Context expansion recovers
three groups missed by top-five selection. It must not be assumed to be uniformly
harmful or removed from production on the basis of the earlier three-query trace.

Every annotated group reaching generation is cited in the final answer in this
sample. Conversely, missing a particular annotated provision does not establish
that an answer is wrong: the refund case uses official NCH FAQ evidence instead
of the benchmark's named Act section. These are evidence-selection measurements,
not legal-accuracy scores.

The main outstanding provenance item is **the exact live Render commit and its
environment overrides**. Vercel identity, public source parity and protected Render
readiness were verified, but the backend SHA is not exposed by its API. This has
been requested from the developer; it remains an explicit Phase-1 closure item.
Do not label this as a fully attested production reproduction until it is supplied.

## Repository and production identity

- Inventory covers all 326 HEAD-tracked files: 67 Python sources, 32 tests, 30 web
  source files, 21 documentation files, 64 raw snapshots, 97 benchmark/report files
  and 15 configuration files. All Python files were parsed for imports and public
  symbols. Relevant API, ingestion, retrieval, generation, validation, UI, history,
  security and experiment entrypoints were inspected. Raw snapshots were hashed;
  the unrelated staged PDFs and private transcript were excluded and not read.
- All 95 baseline backend/script Python ASTs match the verified diagnostic image.
  This verifies the replay's source identity, not the live Render container's SHA.
- Active Vercel deployment: `dpl_HyE9Nt58mHmKafTavfjxgXp3azgY`, Ready, frontend
  commit `900d6e2df67ac137e704f4a58e5c1df3419dd87b`, alias
  `https://nyaya-ai-brown.vercel.app`.
- Render API: `https://nyayaai-api-aq4k.onrender.com`. Public coverage: HTTP 200,
  52 snapshots, six active life areas, local preview false. Protected readiness:
  HTTP 200, `ready: true`, 52 documents. No credentials/database identities logged.
- Replay image: `nyayaai-backend:git-bytefix`, image ID
  `sha256:af6ca5652d398b19a1de7b71d3d24612d5dd5926141b219066209ceb5abce849`.
- Pinned release: `everyday-2026-12-09`, 52 snapshots, 469 complete parent provisions,
  471 chunks and 471 existing OpenAI vectors. Source release and model settings in
  the live API are consistent with this image; runtime environment values and the
  live provider model are not directly exposed by the public response.

Public production source metadata matches the pinned image exactly. Every scoped
local parent and chunk record matches its pinned reconstruction. Production-image
and local-preview registrations have identical corpus IDs. The database was opened
with `default_transaction_read_only=on`. No source was indexed, re-embedded, deleted
or restored for this task. A fresh production vector-by-vector export was not made;
protected readiness checks completeness, not every remote vector's numerical value.

An additional source-only probe loaded the unchanged worktree's full local manifests,
including their historical exclusions: its corpus IDs, all parent records and all
chunk records match the production bundle. The original local env opts into preview;
release and model overrides are unset, so candidate-code defaults apply locally.
No local API/frontend was running at the start. The preserved database contains
53 snapshots / 478 chunks and vectors in total; seven archived chunks belong to the
inactive scope and are not searched. No HNSW or IVFFlat index is present.

### Baseline configuration

| Setting | Pinned replay value |
| --- | --- |
| Embeddings | OpenAI `text-embedding-3-small`, 1,536 dimensions |
| Stored embedding configurations in active scope | Exactly 471 vectors for that provider/model/dimension |
| Search | Exact pgvector cosine; no ANN index or hybrid/reranker call in live path |
| Initial candidates / final chunks | 20 / 5 |
| Optional selected-topic preference | +0.01 for ordering only; global corpus remains searched |
| Parent selection | Initial parent map deduplicates IDs for the 20 chunk matches; final top-K is still selected by chunks, then that parent map is filtered to selected IDs |
| Expansion | Existing Consumer instrument links, then existing bounded context rules |
| General context budget | At most six added parents / 12,000 characters; separate Consumer instrument rules also apply |
| Generation | OpenAI `gpt-6-luna`, prompt 8, output schema 5 |
| Generation limits | 900 output tokens, 45-second provider timeout, zero retries |
| Context guard | Existing conservative 65,536-byte application guard; no parent truncation |
| Citation spans | Existing mechanical approximately 900-character passages; complete parents retained |
| Storage / reasoning | Provider `store: false`; reasoning effort `none` |
| Request history for benchmark | Empty; original public fixture question only |

All 24 baseline provider responses report `gpt-6-luna`. The public production API
does not return its provider model; do not substitute this replay observation for
live model attestation. Pricing/billing was not queried, so no dollar cost is invented.

## Actual execution path

```mermaid
flowchart TD
    UI[ChatPanel: submit question, topic and bounded active history] --> WEB[Next.js POST /api/chat]
    WEB --> SECURITY[Same origin, input limits, session, guest/account quota]
    SECURITY --> PROXY[Shared proxy credential; forward to Render]
    PROXY --> API[FastAPI POST /api/questions]
    API --> BOUND[Input validation, proxy check, rate/concurrency limits]
    BOUND --> SERVICE[AnswerService.answer]
    SERVICE --> CORPUS[Pinned release, source exclusions, global collections]
    CORPUS --> QUERY[QuestionRequest: prior user facts plus current question]
    QUERY --> EMBED[One OpenAI query embedding]
    EMBED --> PG[Exact pgvector search: top 20 chunks]
    PG --> RAWP[Collect complete parents; deduplicate IDs but retain 20 chunk matches]
    RAWP --> FIVE[Optional topic preference; keep 5 chunks]
    FIVE --> PARENTS[Filter the parent map to the selected chunk parent IDs]
    PARENTS --> CONSUMER[Existing Consumer instrument expansion]
    CONSUMER --> CONTEXT[Existing bounded context expansion]
    CONTEXT --> EVIDENCE[make_evidence: complete parents and stable IDs]
    EVIDENCE --> SPANS[Complete text represented as source spans]
    SPANS --> GEN[OpenAI JSON-schema generation]
    GEN --> VALIDATE[Resolve span IDs, exact quotes, status and schema checks]
    VALIDATE --> PUBLIC[public_response: allowlisted metadata and citations]
    PUBLIC --> ZOD[Next.js and browser response validation]
    ZOD --> VIEW[AnswerView: opening, status, claims, background, sources]
```

`backend/query_planning.py`, manual multi-query comparison, hybrid retrieval,
reranking, local Ollama generation and OpenRouter are experimental/alternative
code, not called by this production question route. The OpenAI span builder reuses
Ollama's message-input validation function; this does **not** make an Ollama request.
No planner, decomposition, new links, GraphRAG, LangGraph or new heuristic ran here.

The same source graph also contains important boundaries:

- Temporary chat has no default persistent history. Explicit saved history is
  owner-scoped; provider storage and raw question logging remain disabled.
- With active history, retrieval concatenates previous user facts; assistant text
  is excluded from the retrieval query but retained as untrusted generation context.
  The original reported failures' topic/history are unknown. The benchmark uses no
  history; history contamination is not required to reproduce the park refusals.
- Frontend timeout is 95 seconds, backend HTTP deadline 90 seconds and provider
  timeout 45 seconds in candidate code. Existing timeout handling does not retry.
- `require_ready` runs before embedding and again inside exact search, performing
  per-corpus checks. Local diagnostic timing includes this code, but no hosted SQL
  timing was collected; it is not a proven explanation of production latency.

`search_exact` already deduplicates the parent records associated with the initial
20 chunks. That is not parent-grouped ranking: `search_collections` still spends
its five selection slots on chunks before filtering the parent map. The trace's
`parent_dedup` stage is this resulting unique selected-parent set, not a new step
added to production.

## Reproduction protocol

Two pre-existing suites were frozen independently:

1. The 10 original questions and target groups in
   `data/evaluation/retrieval_strategies.json`. Its manual rewrites, decomposition
   queries and experimental link arms were **not executed**.
2. The 14 questions, navigation preferences and document/provision-prefix targets
   in `scripts/verify_everyday.py`. No annotations were changed after seeing results.

Checksums are saved in `preflight.json`. The older cross-domain report used 37
snapshots, including the now-quarantined Registration source. The current release
uses 52 active snapshots and excludes that source. Historical scores across those
scopes are not a controlled before/after comparison. The older Consumer-only,
rights/police and generation reports were inventoried as historical references;
they were not silently merged into this 24-question baseline.

The current Windows checkout's cross-domain JSON byte checksum differs only because
of CRLF endings: after LF normalization it exactly matches the historical fixture
hash `6dbf06b3825f136dd15800d726cc57641bda08ad1b9d73fc2e5efa4f171911f3`.
The question/target content was not changed; raw checkout hashes remain recorded.

The harness calls the existing `search_collections` and observes its real function
boundaries. A separate read-only broad rank query records each expected provision's
position; it does not change selected evidence and is not the Phase-2 grouped-parent
experiment. Public synthetic evidence is cached under ignored `.cache` solely to
generate against exactly the same parents without paying for duplicate embeddings.

Generation uses the current generator, source-span resolver and API projection.
The experiment-only response observer records status/counts before validation;
it does not replace, repair or resubmit model output. No real user questions were
used or logged by this run. Provider request/credential data is not persisted.

## Measured baseline results

| Measure | Cross-domain 10 | Everyday 14 |
| --- | ---: | ---: |
| Annotated candidate-target groups | 17 | 14 |
| Eligible groups in active corpus | 16 | 14 |
| In initial top 20 | 14 | 14 |
| In final five, after parent deduplication | 6 | 12 |
| After existing expansion | 9 | 12 |
| In generation evidence and source spans | 9 | 12 |
| Cited in final answer | 9 | 12 |
| Final statuses | 7 answered / 3 insufficient | 12 answered / 2 clarification |
| Input preparation / generation validation failures | 0 / 0 | 0 / 0 |
| Provider generation input tokens | 76,032 | 94,359 |
| Provider generation output tokens | 2,480 | 2,850 |
| Median instrumented retrieval trace | 1.094 s | 0.828 s |
| Median generation call | 4.124 s | 2.260 s |
| Retrieval p95, nearest rank | 6.876 s | 1.790 s |
| Generation p95, nearest rank | 6.556 s | 4.709 s |

Totals: **24 query embeddings**, 421 locally counted embedding input tokens;
**24 generation attempts**, 170,391 provider-reported input tokens and 5,330 output
tokens. No generation reruns, provider retries or source embedding calls occurred.
The estimated input ceiling was 300,000 tokens and the output ceiling 900 per call;
every call completed below its output cap. Input estimates are not billing figures.
The largest actual output was 443 tokens; reported cached input tokens total zero.
The live browser probe below is an additional API request, not included in those
baseline provider token totals because production does not expose usage publicly.

The retrieval trace includes instrumentation, source preparation and a diagnostic
broad rank query. Its timing is not an exact production HTTP latency. Startup/source
warmup, UI rendering and network path are outside the local per-call measurements.
Generation calls were sequential. This is a small benchmark, not a load test.

### Per-question attribution

See [all 24 questions and 31 target groups](rag-recovery-phase1-cases.md) for exact
parent/span/citation transitions and broad rank positions. Important distinctions:

- `park_woman`: BNS conduct candidates first appear at broad chunk rank 22, beyond
  the initial 20; reporting BNSS 173 is rank 12 and then dropped by final top-five
  selection. The model receives neither annotated group and returns insufficient.
- `park_unknown`: conduct candidates are rank 31; reporting is rank 10. Both miss
  final evidence. Gender-specific applicability and anonymity remain unresolved
  conditions in the original fixture, not facts a retrieval change may invent.
- `park_reordered`: conduct/reporting candidates are ranks 7 and 19, both in the
  20-candidate pool but excluded by the final five. The model again abstains.
- `home_pressure` and `workplace`: the existing expansion restores three missing
  target groups, which are then cited. A first selection gap is therefore recovered,
  not a permanent evidence loss.
- `rent`: the Registration target is unavailable by deliberate jurisdiction
  quarantine. Its absence is not a deduplication defect and must not be bypassed.
- `consumer_refund`: Act section 39 is not selected, but official NCH FAQ 43 supplies
  an alternative cited basis. This is an annotation/source-selection miss, not by
  itself evidence of hallucination.
- `online_returns`: the annotated seller provision is dropped; inventory-commerce
  material is supplied instead. Source applicability requires review even though
  the generator returns `answered`.
- `violence_support`: the annotated One Stop Centre guidance is dropped; the answer
  uses existing domestic-violence sources. Assess the resulting answer separately
  from whether that particular new source was selected.

There are **zero duplicated-parent slots in the final five** across these 24 cases.
The initial 20-candidate pools also contain no repeated parent IDs in this sample.
There is no measured top-K capacity loss due to duplicates in this sample. This does
not invalidate a grouped-parent experiment on a broader corpus, but it removes any
basis for claiming it already fixes these failures.

Zero-call artifact checks confirm complete parent text survives passage assembly
and the actual generation request; no exceptions were silently cut to fit. Every
used span ID exists, no seed parent is removed by expansion and no context-budget
warning occurs. All 24 API projections preserve claims/background and the provider's
status. These mechanical checks do not verify that every claim is legally entailed;
`claim_support_verified` remains false.

## Live production boundary check

One existing public synthetic refund fixture was submitted once through Chrome in
temporary guest mode, Automatic, with empty history and saving disabled. Browser
observation recorded only this request's response shape and timing, not cookies,
proxy credentials or other traffic.

Result: HTTP 200 in **13.233 seconds**, status `answered`, official NCH FAQ 43
citation. The API's claim text appears unchanged in the rendered answer and its
source link is visible. This verifies the live UI -> proxy -> API -> response ->
render path for that case. It does not expose the hosted retrieval internals or
provider token usage, establish general answer quality or resolve backend SHA
attestation. The separate protected readiness response verifies 52 sources ready.

## Phase 2 comparison matrix - deliberately not executed

| Arm | Status | Required control before use |
| --- | --- | --- |
| Existing baseline | Measured above | Freeze these exact fixtures, source IDs, model and settings |
| Existing pipeline, automatic expansion disabled | Awaiting review | Toggle only expansion in experiment; retain full parents and exclusions |
| Broad exact search, unique-parent grouping before top-K | Awaiting review | Same vectors/query; count candidate parents and compare evidence selection |
| Oracle generation | Awaiting review | Human-verify appropriate complete provisions/conditions; excluded evidence stays excluded |
| Full-domain long context, no vector retrieval | Awaiting review | Preflight context and paid-token caps; skip oversized requests rather than truncate exceptions |
| LLM listwise evidence selection | Awaiting review | Fixed broader pool and generation model; measure selector cost/latency separately |

No arm has hypothetical improvement numbers. Generation-model experiments remain
separate from retrieval experiments. New incident examples need prospective,
privacy-safe annotations in a separately versioned regression suite; they must not
be used to handcraft answers or alter this completed baseline's targets post hoc.

## Recommended minimal architecture and review gate

Retain plain Python/FastAPI, exact pgvector, pinned sources and source-span citations
as the baseline. No framework, planner or new linking layer is justified by Phase 1.
The next measured question is evidence selection between the broad candidate pool
and final generation input; use the independent controlled arms above to choose
the smallest change, if any. Keep existing expansion on production until the
controlled comparison establishes its benefits/costs. Scope exclusions and source
integrity are mandatory in every arm.

Before Phase 2: confirm the live Render SHA and nonsecret runtime model/release
values, review the per-question table and applicability concerns, then approve
the controlled experiment phase and its context/cost limits. This checkpoint
does not approve an architectural change or deployment.

Short learning check: for `park_woman`, explain why a provision at rank 12 misses
a five-chunk selection and why deduplicating those five already-unique parents
cannot recover it. Then contrast that with the expansion recovery in `home_pressure`.

## Artifacts and verification

- [Production identity and unresolved provenance](../data/reports/rag-recovery/production-identity.json)
- [Corpus/config preflight](../data/reports/rag-recovery/preflight.json)
- [Actual local-source parity](../data/reports/rag-recovery/local-source-parity.json)
- [Read-only database/index audit](../data/reports/rag-recovery/database-audit.json)
- [Every tracked file and Python import/symbol inventory](../data/reports/rag-recovery/repository-inventory.json)
- [Pinned-image Python source identity](../data/reports/rag-recovery/runtime-source-identity.json)
- [Per-question retrieval stages, IDs, hashes and latency](../data/reports/rag-recovery/baseline-retrieval.json)
- [Synthetic generated answers, span IDs and provider usage](../data/reports/rag-recovery/baseline-generation.json)
- [Derived metrics and Phase-2 statuses](../data/reports/rag-recovery/summary.json)
- [Live browser response and rendering proof](../data/reports/rag-recovery/production-browser.json)
- [Zero-call artifact invariants](../data/reports/rag-recovery/artifact-validation.json)

Focused existing checks: 55 passed, three database-dependent cases skipped. The
actual diagnostic used read-only PostgreSQL and verified all 469/471 source records;
those checks are distinct from the skipped test fixtures. Git snapshot-byte checks
pass for all nine webpages. Diagnostic artifact checks pass for all 24 cases.

Reproduction uses `scripts/rag_recovery_diagnose.py` with `preflight`, `retrieve`
and `generate` modes inside the pinned image, worktree mounted at `/recovery` and
original runtime secrets supplied through the existing env file. Paid modes refuse
to overwrite existing reports and do not retry. Do not paste credentials into commands.
For a separately authorized reproduction, pass the same fresh `--run-label` to all
three modes; keep the current reports immutable. Do not rerun paid modes merely
to review the saved results.
Zero-call review: `python scripts/rag_recovery_summarize.py`,
`python -m scripts.rag_recovery_validate` (requires the ignored replay evidence cache)
and `python -m scripts.verify_git_web_snapshots`. The original application checkout,
its staging area and the corpus remain untouched.
