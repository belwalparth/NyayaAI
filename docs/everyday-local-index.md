# Everyday sources in the local chat

On 2026-12-09 the user resumed the saved expansion by requesting indexing. The usable batch adds 16 snapshots and 100 excerpts to local pgvector: 52 active snapshots / 471 chunks overall. The downloaded files remain separate from their eligibility: `data/raw/everyday/excluded.json` records three held files. The image-only job-fraud/manual PDFs were not OCRed. The 2026 e-commerce PDF has incomplete extracted provision numbers and commencement wording; it is not active. Selected 2020 provisions avoid known changed subrules, but this is not a complete current-law consolidation.

## Data flow and safeguards

1. PDF records in `pdf.manifest.json` preserve source metadata, whole provision boundaries, physical page offsets and text checksums. The Model Tenancy Act includes complete clauses spanning pages, and its repair schedule; it is explicitly a nonbinding model, not enacted nationwide law.
2. Web records in `web.manifest.json` pin raw HTML bytes, deterministic extracted text and exact excerpt offsets. The standard-library reader executes no HTML and fetches no resources. Scripts/styles are excluded; reviewed boundaries omit navigation, duplicate article copies, stale fee tables and irrelevant statistics. Web evidence has no fabricated PDF pages. `.gitattributes` preserves the raw snapshot bytes across checkout.
3. `python -m scripts.index_everyday` preflights by default. `--live --max-input-tokens 20000` explicitly imports and embeds only missing text into the opted-in local database. Exact stored text/model matches may reuse database vectors. Hosted runtimes/databases are refused. There is no vector-in-memory cache or new schema/framework.
4. Only the existing local-preview collection branch registers this batch. Navigation preferences do not exclude other life areas from Automatic retrieval. Existing provenance/citation checks and Registration exclusion remain. The bounded supporting-context rules add model scope/definitions/exclusions, and repair responsibilities where relevant. The model's applicability still depends on actual state/UT law; this batch does not add that state-law corpus.
5. Browser requests flow through the existing Next.js chat proxy to FastAPI, local pgvector retrieval and the existing generator. Web citations now use the original URL without a `#page=` fragment. Source metadata and coverage notices retain the relevant limits.

## Verification and practical limits

The source preflight totals 18,035 tokens. Indexing made 100 new source-embedding requests. A separate read-only check found all 100 stored embeddings matching their text hashes and no pending vectors, with zero additional embedding requests. No old corpus was re-embedded.

Fourteen public synthetic retrieval probes across all six life areas found the annotated new candidate in 12 cases. Online returns found the inventory-sale provision instead of the annotated seller provision; shelter support retrieved existing DV provisions rather than the new One Stop Centre excerpt. All 14 evidence sets fit the generation-input limit. These are candidate counts, not legal accuracy scores; preserve misses before any future ranking experiment.

Three real synthetic browser requests checked two deposit formulations and DigiLocker. Deposit answers distinguished the model limit from a national obligation and gave general information; neither decided a state-specific tenancy. The digital-document answer cited the official webpage and the UI displayed no invented page number. Generation still depends on source availability, relevance, user facts and model compliance. Traceability checks do not independently prove legal entailment.

Final checks: 178 backend tests passed with local disposable database integration. Frontend type-check, lint and production build passed; tests 14 passed and two DB integration checks skipped. Runtime settings were isolated from test fixtures after initial inherited local-preview/proxy-secret failures. The first probe was interrupted during service refresh before a report; it is not a completed result. No automatic retries of generated answers were performed.

Evidence is saved in `data/reports/everyday.*.json`. Three browser requests reported 62 query-embedding tokens, 26,582 generation input tokens and 703 output tokens; the separate 14 retrieval probes used 223 query-embedding tokens. Source indexing and browser smoke checks are distinct work. No actual user conversation was saved, and no production settings or deployment changed.

## Reproduction

In the existing local runtime environment:

```text
python -m scripts.index_everyday
python -m scripts.index_everyday --check --output data/reports/NEW-stored-check.json
python -m scripts.verify_everyday --output data/reports/NEW-retrieval-check.json
```

The retrieval command makes query-embedding requests; the check command does not. Existing report paths cannot be overwritten. Restart local API workers only after all enabled source vectors are ready. Default hosted coverage remains the seven Consumer snapshots.

Optional learning exercise: trace the deposit excerpt across PDF pages 8–9, its manifest checksum, chunk ID and stored embedding. Change one character in a temporary manifest's expected text hash and confirm loading refuses it. Explain why a valid checksum establishes source integrity while it cannot establish that the model law applies to a particular state.
