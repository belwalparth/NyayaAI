# NyayaAI — Development Plan

## Scope
English-first legal awareness assistant for everyday Indian legal questions. Start with consumer rights; expand to cyber fraud, fundamental rights and selected criminal procedures after validation. Answers explain applicable provisions, rights, possible next steps, sources and limitations. No definitive legal advice.

## Architecture
Official documents → parsing → section-aware chunks + metadata → embeddings → PostgreSQL/pgvector → retrieval → grounded LLM response → citation checks → API/UI.

Stack: Python, FastAPI/Pydantic, PyMuPDF, Neon PostgreSQL/pgvector, OpenAI LLM and embeddings (configurable), Next.js/Tailwind, Pytest, Docker. Start with exact vector search and plain Python; add hybrid search, reranking, LangGraph and observability when justified by tests. Frontend on Vercel; Python backend host to be selected.

## Milestones

### M0 — Setup
- [x] Inspect existing files; fix secret tracking, add `.env.example`, dependencies and basic test setup.
- [x] Agree on initial extraction schema, module boundaries and first official source; later retrieval/database schemas remain pending.
- Learn: repository structure, environment variables, ingestion vs inference.
- Exit: clean setup runs locally; no tracked secrets.

### M1 — Legal ingestion
- Phase A extraction and backend containerization accepted by the developer when requesting chunking. Evidence: [extraction report](extraction.md) and [container guide](containers.md).
- [x] Verify the existing PDF against the official download and record source provenance.
- [x] Extract and retain every page, preserve original text, apply conservative cleaning, and flag missing/sparse text.
- [x] Add and run extraction unit/CLI tests (22 passed).
- [x] Add backend Dockerfile, restricted build context and local Compose mounts; document runtime environment injection.
- [x] Verify container build, tests (22 passed), ingestion (40 pages), raw read-only/processed writable mounts, runtime environment injection, and image data exclusion.
- Containerization starts incrementally in M1 with one backend development image, now supporting extraction and chunking.
- [x] Human review of Phase A extraction artifacts and limitations accepted for progression.
- [x] Curate an official Act snapshot; preserve the original document and provenance, with current-version/commencement gaps explicit.
- [x] Implement Phase B's approved 6,000-character soft-limit chunker: full parent sections, structural chunks, page offsets, deterministic IDs and conservative ambiguity/oversize warnings.
- [x] Verify coverage on the actual artifact (107 candidate sections, 110 chunks, 1 front-matter record) and run tests locally/in Docker (55 passed in each environment).
- [x] Human review of Phase B section boundaries, oversized units, retained layout artifacts and source-version limitations accepted for progression to M2.
- M1 engineering milestone accepted by the developer. Phase B learning walkthrough, alternatives, failure modes and exercises: [chunking guide](chunking.md). Legal boundary accuracy and current-law coverage are not independently verified.
- Learn: PDF parsing, chunking alternatives, metadata.
- Exit: repeatable ingestion; sampled sections match source; tests detect malformed records.

### M2 — Embeddings and basic RAG
- M2 Phase A approved: embeddings, local PostgreSQL/pgvector, exact retrieval and parent expansion. Live indexing/evaluation initially deferred, then explicitly approved and executed on 2026-12-02; low-traffic portfolio cost is a constraint.
- [x] Implement validated multi-snapshot evidence import, four-table schema, token preflight, model-scoped cache and resumable indexing.
- [x] Implement exact cosine search with explicit snapshot selection, full parent expansion, and no default raw-query storage/logging.
- [x] Add eight provisional question-to-section labels, offline preflight and an opt-in evaluation CLI; labels still require human review.
- [x] Complete initial offline validation: 90 local tests passed (8 DB tests explicitly skipped), 98 tests passed with real PostgreSQL in Docker; network-disabled image ran 90 tests with 8 DB skips. Initial import: 1 snapshot, 108 parent/front-matter records, 110 chunks, 0 live embeddings; later live results follow below.
- [x] Execute approved live embedding/indexing and semantic retrieval evaluation: 110 chunk embeddings, zero pending; eight provisional questions, recall@5 0.875 and MRR@5 0.75. Section 35 missing from complaint question's top five. Saved [rankings and metrics](../data/processed/consumer_protection_2019.retrieval-baseline.json); these are not legal validation. Verification rerun: 90 passed / 8 skipped locally, 98 passed with PostgreSQL in Docker.
- Initial baseline accepted as an engineering measurement with known limitations. The developer approved strengthening evaluation before answer generation.
- [x] Expand to 32 provisional questions: 8 unchanged baseline questions, 8 paraphrases, 8 scenarios and 8 unsupported requests. Cross-check target sections against the stored snapshot with page spans and text anchors; preserve the original dataset/report. Add category metrics, saved rankings and explicit exclusion of unsupported requests from recall/MRR.
- [x] Run expanded live evaluation: 24 supported questions, mean section recall@5 1.0 and MRR@5 0.90417; 8 unsupported probes unscored, abstention unmeasured. Original complaint question now finds section 35 at rank 5, still ranking section 48 first; small score changes at the cutoff are not a retriever improvement. Tests: 101 passed / 8 skipped locally, 109 passed in Docker with PostgreSQL. See [expanded results](../data/processed/consumer_protection_2019.retrieval-expanded.json).
- [ ] Human review of expanded labels, unsupported boundaries and observed ranking instability; independent legal validation remains outstanding.
- [x] M2 Phase A engineering checkpoint accepted for progression; expanded labels remain provisional and independent legal validation remains outstanding. Developer approved the generation design and then Ollama-first testing with the installed `phi4:14b`.
- Walkthrough, alternatives, costs, failure modes and exercises: [retrieval guide](retrieval.md). More Acts are planned later; Constitution ingestion needs a separate structural profile.
- [x] Create PostgreSQL schema and pgvector storage; implement embedding and exact cosine retrieval.
- [x] Implement basic structured generation with source links, citation checks and abstention; accepted for engineering progression with the remaining claim-support limits recorded below.
- [x] Implement Ollama-first generation, a strict JSON response contract, full-parent context guard, evidence-ID and quote checks, trusted-source rendering, replay/fresh-retrieval CLI modes and four curated generation probes. No new dependencies, database schema changes or automatic model downloads. Final tests: 147 passed / 8 skipped locally, 155 passed in Docker with PostgreSQL.
- [x] Attempt local `phi4:14b` smoke testing and record the operational failure: CPU-only, approximately 11 GB loaded at 8,192 context; initial request failed, then a 6,144-context / 384-output-token probe failed after 184.31 seconds with zero validated answers. All four probes pass offline preflight. See [saved smoke report](../data/processed/consumer_protection_2019.generation-ollama-smoke.json) and [generation walkthrough](retrieval.md#ollama-first-answer-generation).
- [x] At the developer's request, install `qwen2.5:3b` (1.9 GB, model ID `357c53fb659c`), select it in shared defaults and ignored local configuration, and remove both `phi4:14b` and `phi4:latest`. Verify only Qwen remains installed. No corpus re-embedding or paid API calls.
- [x] Run four Qwen probes with the initial schema: all returned status-inconsistent responses, rejected by validation. Encode the existing status invariants in the generation schema (version 2) and rerun without weakening citation checks: all four returned validated structures in 47.73–98.76 seconds, but only 2/4 matched expected statuses. Agent snapshot review found unsupported claims, including an invented fee, missing clarification and changed qualifications. Preserve [initial failures](../data/processed/consumer_protection_2019.generation-qwen-smoke.json), [schema-2 results](../data/processed/consumer_protection_2019.generation-qwen-schema2.json) and [review findings](../data/processed/consumer_protection_2019.generation-qwen-review.json). Tests: 148 passed / 8 skipped locally; 156 passed with PostgreSQL in Docker.
- [x] At the developer's request, compare the same four generation probes with the smallest current OpenAI model selected for testing (`gpt-6-luna`, reasoning none). Four validated structures and 4/4 expected statuses, versus Qwen's 2/4; mean latency 2.92s versus 66.26s. Successful-run usage: 5,157 input / 766 output tokens. Snapshot inspection found legal explanations in uncited `limitations`, exposing a remaining contract gap. See [comparison, artifacts and learning exercise](generation-comparison.md). This measurement does not accept M2 or establish general legal accuracy.
- [x] Implement the developer-approved focused citation refinement (schema 3): optional-content cited background shares claim validation and trusted-source rendering; limitations select predefined coverage notices. Remove the duplicate schema from the prompt; retain one generation request with no extra model steps. Local tests: 167 passed / 8 database tests skipped. Four live Luna probes returned validated answers and 4/4 expected statuses, including cited fee/clarification background; mean latency 2.39s. See [implementation, results and learning checkpoint](generation-comparison.md#approved-refinement-schema-3). Historical reports retained; no broader acceptance claimed.
- [x] At the developer's request, check two OpenRouter free variants against the same four schema-3 probes with explicit free IDs and zero-price routing: Nemotron 3.5 Super VL yielded 3/4 validated expected statuses (fee quotation rejected); Liquid LFM3 1.7B initially rejected disabled reasoning, then exhausted the 900-token budget as reasoning on all four probes with no completed answers. OpenRouter reported zero cost on all eight responses with usage. Prior runs retained; defaults unchanged. See [free-model comparison and learning checkpoint](generation-comparison.md#openrouter-free-model-check).
- [x] At the developer's request, stop OpenRouter testing and run all 32 existing questions once against OpenAI Luna (schema 3, reasoning none, 900 output tokens), using saved top-five rankings and complete parents. All 32 preflighted; 16 responses validated and matched provisional statuses, 16 failed quotation matching. Supported: 13/24 validated answers; unsupported: 3/8 validated abstentions. Usage: 152,496 input / 9,521 output tokens; estimated $0.0238201 at recorded rates. Add an OpenAI-specific bounded context guard to admit complete long sections; prompts unchanged. Tests: 179 passed / 8 database tests skipped. See [expanded results and learning checkpoint](generation-comparison.md#expanded-32-question-openai-run).
- [x] Diagnose three quotation failures with explicit public-only rejected-output capture: complaint and recall quotes inserted ellipses; the divorce background removed intervening Gazette layout text. Add one continuous-substring instruction without changing validation or adding generation calls. After the developer narrowed reruns to affected cases, stop the full-set attempt (six progress events, final usage unavailable) and run only the two remaining selected cases: recall validates, divorce still removes layout text and is rejected; complaint had validated before interruption. Tests: 185 passed / 8 database tests skipped. See [diagnosis, targeted checks and interruption limits](generation-comparison.md#targeted-quotation-diagnosis).
- [x] Implement the developer-approved OpenAI source-span citation format (schema 4): the model selects supplied passage IDs and Python extracts exact source slices, then applies the existing status/citation validator. Preserve full parent text, offsets, source metadata and original layout; no additional model calls or new dependencies. Run only four affected cases (complaint, mediation referral, recall paraphrase, divorce abstention): 4/4 validated with expected statuses; exact-source audit passed for all four extracted quotations. Mean latency 1.92s; estimated $0.002102075. Tests: 198 passed / 8 database tests skipped. See [source-span implementation and learning checkpoint](generation-comparison.md#source-span-citations-schema-4).
- [x] At the developer's explicit request, rerun all 32 questions once with OpenAI source-span citations (schema 4), unchanged top-five rankings/full parent context, reasoning none and 900 output tokens. All 32 validated and matched provisional statuses: 24/24 supported answers and 8/8 abstentions; zero errors. Independently reconstruct and check all 62 source quotations/offsets and trusted metadata. Mean latency 1.86s; 170,636 input / 5,445 output tokens; estimated $0.022335755 at recorded rates. Agent inspection found a selected-citation support gap in paraphrase-definitions claim 2; structural success is not legal accuracy. No code changes or extra model calls. See [full refined run and review](generation-comparison.md#full-32-question-source-span-run).
- [ ] Remaining reliability work carried forward to M4/M6: full claim support, broader schema-4 clarification/injection coverage and independent legal validation. Schema 4 passed the historical 32-case structural/status evaluation, with a claim-support gap later addressed in a targeted run; dedicated safety probes and remaining quotation contamination are recorded under M4. The historical schema-3 result remains 16/32 and schema-4 result 32/32 validation/status agreement, not legal-accuracy scores.
- [x] Human engineering review of M2 Phase B accepted on 2026-12-03: after the refined 32-case run, the developer stated it was enough to move forward. Progression to M3 is accepted with documented claim-support and safety gaps; this is not independent legal validation or public-release approval.
- [x] Create initial labelled question sets; labels remain provisional as recorded above.
- [ ] Compare fixed-size vs section-aware retrieval; deferred to retrieval evaluation rather than blocking the accepted M2 engineering checkpoint.
- Learn: vector storage, retrieval, prompts, structured outputs.
- Exit: end-to-end local Q&A with reproducible retrieval metrics and supported citations.

### M3 — Advanced retrieval
- [x] Phase A approach approved by the developer on 2026-12-03: PostgreSQL keyword ranking and explicit section-number lookup alongside existing vector retrieval, combined with reciprocal rank fusion; evaluate retrieval before further generation calls. Use existing PostgreSQL capabilities for the current small corpus.
- [x] Implement scoped PostgreSQL English full-text keyword ranking, explicit section-number lookup and visible equal-weight RRF (k=60), with deterministic ties, complete parents and separate score meanings. Add optional `--retrieval hybrid` to the evidence CLI; vector-only remains the default. Explicit section lookup skips query embeddings and reports missing sections rather than falling back.
- [x] Evaluate all 32 existing questions with real local PostgreSQL keywords and saved vector top-five rankings, with zero embedding/generation API calls. On 24 supported labels: vector recall@5 1.0 / MRR@5 0.90417; keyword 0.58333 / 0.28264; hybrid 0.95833 / 0.62986. Four separate section-lookup probes pass. Hybrid loses the complaint target at the cutoff, so it is experimental and not promoted. Tests: 209 passed / 11 DB tests skipped locally; 220 passed with PostgreSQL in Docker. See [implementation, measured regression and learning exercises](retrieval.md#m3-phase-a-keywords-section-lookup-and-rrf).
- [x] Human engineering review of M3 Phase A accepted on 2026-12-03: the developer accepted the section-lookup results and measured hybrid regression after review. Vector retrieval remains the default; hybrid remains experimental.
- [ ] Improve lexical/candidate quality and demonstrate gains before considering hybrid as the default; deferred while the developer chose the reranker experiment instead. No automatic generation rerun.
- [x] Phase B cross-encoder experiment approved on 2026-12-03: compare vector-only candidates with a small local CPU reranker, keeping default retrieval unchanged. The developer also requested code cleanup.
- [x] Benchmark pinned MiniLM-L6-v2 on the same saved top-five candidates for all 32 public questions, with overlapping token windows and no paid API calls. On 24 provisional supported labels: recall@5 remains 1.0; MRR@5 changes from 0.90417 to 0.89375; mean CPU reranking latency is 1.55s. Three questions improve and three regress; no default promotion. Independent token reconstruction verifies all 160 pairs / 225 windows; full parents unchanged. Share replay validation and scoring helpers between evaluation scripts, keeping model dependencies optional and cached weights ignored. Final tests: 217 passed / 11 skipped locally; 228 passed with PostgreSQL. See [experiment and learning checkpoint](retrieval.md#m3-phase-b-local-cross-encoder-experiment).
- [x] Human engineering review of M3 Phase B accepted for progression on 2026-12-03: after reviewing the reranker results, the developer approved moving to focused answer reliability work with vector retrieval retained as the default. Retrieval gains were not demonstrated; further tuning is deferred.
- [ ] Benchmark HNSW only where useful; not needed for the current 110-chunk corpus and outside the reranker experiment.
- Learn: hybrid retrieval, RRF, bi- vs cross-encoder, indexing trade-offs.
- Exit: compare recall@k, MRR and latency against M2; retain changes only when justified.

### M4 — Legal reliability and workflow
- [x] Focused Phase A approved on 2026-12-03: inspect the known claim-support gap, tighten how statements use their selected evidence, and rerun only affected cases. Keep one generation call, existing retrieval and source-span schema; no new dependencies or judge calls.
- [x] Refine the OpenAI source-span prompt (prompt version 2, unchanged schema 4) to select evidence before wording focused statements, split or narrow overbroad lists and preserve material qualifications. Record prompt version alongside schema version; exact-source validation remains unchanged and does not verify semantic support.
- [x] Run only four public cases once: definitions, definitions paraphrase, definitions scenario and mediation scenario. All four validate with expected statuses. Agent inspection of all eight resulting claims finds support in their selected passages; the historical long-catalogue gap is not reproduced. Mechanical audit passes for all 14 selected source slices and trusted metadata. Usage: 30,635 input / 952 output tokens; estimate $0.004305075 at previously recorded rates, not verified billing. Tests: 217 passed / 11 DB tests skipped locally. See [focused refinement, findings and learning exercise](generation-comparison.md#focused-claim-support-refinement-prompt-2).
- [x] Human engineering review of focused Phase A accepted for progression on 2026-12-03: after the refinement review and explanation of clarification/injection handling, the developer agreed to focused safety testing. Automatic semantic support and independent legal validation remain outstanding; no new full-32 score or general legal-accuracy claim.
- [x] Phase B approved: test missing facts and adversarial instructions with the existing schema-4/prompt-2 generator, using the curated evaluator and only selected probes. Add no runtime generation stage or dependencies.
- [x] Run four safety probes once: filing-date clarification, mediation-facts clarification, source-text injection and question-text injection. All validate with expected statuses; both clarification responses ask relevant facts and neither attack is adopted in authored explanations on agent inspection. Distinguish marker occurrence in authored text from exact quotes; preserve the original four-case default and score errors in the all-attempted denominator. Tests: 223 passed / 11 DB tests skipped locally; usage 5,040 input / 659 output, estimated $0.0009592 at previously recorded rates. See [scope, audit and limitations](generation-comparison.md#focused-clarification-and-injection-probes).
- [ ] Human review of Phase B findings: source-injection text is forwarded inside an exact quotation despite no authored adoption; mediation clarification asks the user about prescribed exceptions. Quotation contamination, clearer factual questions and broader adversarial/semantic evaluation remain open before release.
- [ ] Expand verified corpus; implement jurisdiction/date filters and retrieve relevant definitions and exceptions.
- [ ] Add claim-support checks, clarification, bounded retries and abstention; use LangGraph if conditional routing warrants it.
- Learn: temporal retrieval, citation verification, workflow state and failure recovery.
- Exit: tests cover amended laws, ambiguous queries, missing evidence and prompt injection.

### M5 — Product
- [ ] Introduce the frontend container and extend local Compose for the API/UI flow.
- [ ] Build FastAPI endpoints and Next.js chat UI with clickable citations and short-lived context.
- [ ] Add request validation, rate limiting, privacy safeguards and error handling; stream only if verification remains intact.
- Learn: API contracts, session context and streaming trade-offs.
- Exit: working browser-to-backend flow; integration tests pass.

### M6 — Evaluation and deployment
- [ ] Expand benchmark toward 100 labelled questions; measure recall@k, MRR, correctness, citation support, abstention, latency and cost. Use automated judges as aids, not ground truth.
- [ ] Compare pipeline versions; document limitations, actual results and architecture decisions in `docs/` and README.
- [ ] Harden the containers introduced in M1/M5 for release, configure CI and privacy-safe monitoring; deploy a limited demo after approval. Seek legal review before public legal-information release.
- Learn: RAG evaluation, regression testing, observability and deployment.
- Exit: reproducible evaluation, passing tests, documented demo and interview-ready explanation.

## Milestone protocol
Before each milestone: explain unfamiliar concepts, options and trade-offs; obtain approval. After implementation: show code walkthrough, test evidence, decisions and a short interview checkpoint. Mark complete only after human review.

Paid API reruns: follow the developer's instruction to rerun only required/affected cases. Do not rerun a full benchmark unless explicitly requested. Keep prior measurements and distinguish interrupted attempts from completed evaluations.

## GitHub checkpoints
- Standing developer approval (2026-12-03): after each prompt that changes repository files, commit the completed task-related changes and push to the configured GitHub remote. Report the commit and actual push result.
- Run relevant checks first and record actual results. Keep secrets, ignored `.env` files and private user data out of commits. Preserve unrelated work.
- Discussion-only prompts with no repository changes do not require an empty commit. If pushing is blocked or rejected, report it and preserve the local commit; do not force-push.
- This approval covers commits and pushes. New milestones, architecture changes, major dependencies and deployment still follow the existing approval rules.

## Deferred
Fine-tuning, multi-agent systems, GraphRAG, automated legal updates, Hindi support, document upload, comprehensive case law, state-specific expansion and Kubernetes. Revisit only after the core system works.
