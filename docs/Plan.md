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
- Phase A approved for implementation: page-wise extraction only. Implementation and validation evidence: [extraction report](extraction.md). Human review pending.
- [x] Verify the existing PDF against the official download and record source provenance.
- [x] Extract and retain every page, preserve original text, apply conservative cleaning, and flag missing/sparse text.
- [x] Add and run extraction unit/CLI tests (22 passed).
- [x] Add backend Dockerfile, restricted build context and local Compose mounts; document runtime environment injection.
- [x] Verify container build, tests (22 passed), ingestion (40 pages), raw read-only/processed writable mounts, runtime environment injection, and image data exclusion.
- Containerization starts incrementally in M1 with one backend development image; see [container guide](containers.md). Review pending.
- [ ] Human review of Phase A extraction artifacts and limitations.
- [ ] Curate one official Act; preserve original document and provenance.
- [ ] Extract text and build section-aware chunks with verified metadata; handle long sections without losing exceptions.
- Learn: PDF parsing, chunking alternatives, metadata.
- Exit: repeatable ingestion; sampled sections match source; tests detect malformed records.

### M2 — Embeddings and basic RAG
- [ ] Create PostgreSQL schema and pgvector storage; implement embedding and exact cosine retrieval.
- [ ] Generate structured, evidence-grounded answers with source links, citation ID checks and abstention.
- [ ] Create initial labelled questions; compare fixed-size vs section-aware retrieval.
- Learn: vector storage, retrieval, prompts, structured outputs.
- Exit: end-to-end local Q&A with reproducible retrieval metrics and supported citations.

### M3 — Advanced retrieval
- [ ] Add keyword search, direct section lookup and reciprocal rank fusion (RRF).
- [ ] Benchmark cross-encoder reranking and HNSW only where useful.
- Learn: hybrid retrieval, RRF, bi- vs cross-encoder, indexing trade-offs.
- Exit: compare recall@k, MRR and latency against M2; retain changes only when justified.

### M4 — Legal reliability and workflow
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

## Deferred
Fine-tuning, multi-agent systems, GraphRAG, automated legal updates, Hindi support, document upload, comprehensive case law, state-specific expansion and Kubernetes. Revisit only after the core system works.
