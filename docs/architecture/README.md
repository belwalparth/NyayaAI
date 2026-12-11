# NyayaAI architecture artwork

The diagram depicts the implemented RAG path at code snapshot `900d6e2` (2026-12-11).
It is a RAG-focused architecture view, not a claim of complete legal coverage or
independent legal correctness. Recovery experiments and planned features are omitted.

## Files

- [LinkedIn PNG](nyayaai-architecture.png): 3840 x 2160 pixels, opaque dark teal background, 16:9.
- [Vector SVG](nyayaai-architecture.svg): scalable, self-contained 1920 x 1080 viewBox, 16:9.
- [Mermaid source](nyayaai-architecture.mmd): editable graph and directional data flow.
- [Mermaid theme](mermaid-config.json): matching colors, typography and card layout.
- [Export script](render.mjs): renders Mermaid, adds the branded 16:9 frame and rasterizes the same SVG with headless Chrome.
- [Export measurements](exports.json): dimensions, source reference, graph counts and file hashes for the delivered exports.

Upload the PNG to LinkedIn. Use the SVG for resizing or editing without raster blur.
The source graph remains editable in Mermaid-compatible tools; the publication
frame and footer are added by the export script.
The delivered exports were visually inspected; PNG dimensions, SVG aspect ratio,
13 graph nodes, 13 directed arrows and the absence of HTML foreign objects were
checked. If you edit and regenerate the artwork, refresh the measurement hashes.

## Accuracy notes and source audit

| Depicted component | Implemented source |
| --- | --- |
| Curated PDFs, metadata and checksum validation; PDF text parsing with PyMuPDF | `backend/ingestion/extraction.py` |
| Checksum-pinned official webpage text via HTMLParser | `backend/ingestion/web_guidance.py` |
| Complete parent provisions, searchable child chunks and parent IDs | `backend/ingestion/chunking.py`; `awareness.py`; `consumer_updates.py` |
| Source imports, resumable indexing and reuse of matching vectors | `backend/retrieval/database.py`; `indexing.py`; `scripts/index_everyday.py` |
| OpenAI text-embedding-3-small, 1536 dimensions | `backend/retrieval/embeddings.py` |
| PostgreSQL tables for documents, sections, chunks and embeddings; pgvector | `backend/retrieval/database.py` |
| Next.js chat, protected server-side proxy and rendered source links | `frontend/components/ChatPanel.tsx`; `frontend/app/api/chat/route.ts`; `frontend/components/AnswerView.tsx` |
| FastAPI validation, proxy authentication and request limits | `backend/api/app.py`; `contracts.py`; `service.py` |
| Exact cosine retrieval: 20 candidate chunks, optional topic preference, final five chunks | `backend/retrieval/search.py`; `collections.py` |
| Complete selected parent records, existing Consumer instrument expansion and bounded supporting context | `backend/retrieval/collections.py`; `consumer_updates.py`; `supporting_context.py` |
| OpenAI generation using gpt-6-luna and structured source-span selection | `backend/generation/openai_provider.py`; `spans.py` |
| Span-ID resolution, source-quotation matching, schema/status checks and public response projection | `backend/generation/spans.py`; `answers.py`; `backend/api/contracts.py` |
| Production backend Docker image and local Docker Compose services | `backend/Dockerfile`; `frontend/Dockerfile`; `compose.yaml`; `docs/containers.md` |

The dotted ingestion arrow carries parent/child records into PostgreSQL; the
embedding arrow carries vectors. The indexer imports records before filling missing
embeddings. Most awareness excerpts currently have a one-to-one parent/child mapping;
the data model also supports multiple child chunks per full legal provision.

The database is shared by both phases. The phase-level arrow into online inference
denotes the stored-evidence dependency; database reads happen in FastAPI retrieval,
not directly in the browser. The two numbered online rows form one pipeline.
The validated response returns through FastAPI and the Next.js proxy to the UI.

Parent records are initially deduplicated for the candidate chunks, then filtered
to the final selected chunk parent IDs. Existing context rules add whole supporting
provisions. Full parents are supplied to generation as source spans; no new linking
or query-decomposition behavior is implied by the diagram.

Citation validation establishes known IDs, matching quotations and a valid response
structure. It does **not** independently establish semantic/legal claim support;
the API explicitly reports `claim_support_verified: false`.

The deployment footer distinguishes production hosting (Vercel / Render Docker /
Neon) from the existing local Compose setup. The local Next.js Dockerfile runs
development mode; the diagram does not imply that Vercel runs that container.
Authentication, optional saved history, quotas and other ancillary UI flows exist
but are summarized here to keep the RAG view readable.

## Palette and export

Colors derive from `frontend/app/globals.css` and the existing browser-tab mark:
dark teal `#182c35`, cream `#f8f6f0`, muted gold `#a47735`, and light gold `#e0d2ac`.
Arial and Georgia provide portable local font fallbacks; no remote asset or font
download is needed to view the exported SVG.

The renderer is a documentation tool, installed under ignored `.cache`; application
dependencies and logic are unchanged. Install the pinned helper in PowerShell:

```powershell
$env:PUPPETEER_SKIP_DOWNLOAD = 'true'
npm.cmd install --prefix .cache/architecture-renderer --no-save --no-audit --no-fund @mermaid-js/mermaid-cli@12.2.0
node docs/architecture/render.mjs
```

An existing Chrome/Chromium installation is used. Set `CHROME_PATH` if it is not at
one of the script's standard Windows/macOS/Linux paths. The process is headless;
it does not attach to an existing browser session. Mermaid performs the graph
layout; the SVG remains vector artwork. Chrome rasterizes that exact SVG at 2x
resolution for the PNG.
