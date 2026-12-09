# Production release — 2026-12-09

The frontend is live at https://nyaya-ai-brown.vercel.app. Clean production
deployment `dpl_E2eGA9bvB6518o1fEfF2Kta1JRd1` builds commit
`97eee776a3eedfdadb7cd41d68da4d41eabc44e9`, pushed to main. It includes the
larger chat layout and six homepage life sections/common-question sets.

The hosted Neon transfer is complete: 52 documents, 469 parent sections,
471 chunks and 471 existing OpenAI vectors. An isolated production build first
verified its target database identity against Render's protected readiness route,
then inserted public-only rows in a transaction and compared every stored row.
Conflicts cause rollback; account/history tables were unchanged. No new embedding
or generation calls were made. Transfer scripts and payload stay ignored under
`.cache`; the clean production deployment does not include them.

Backend release `everyday-2026-12-09` is committed and pushed, but **activation
is not yet confirmed**. At the last direct Chrome check, Render's coverage route
returned HTTP 200 with only seven Consumer documents. The frontend also exposes
only Consumer in its live chat selector until Render changes. No authenticated
Render access is available here. Check the Render service's deployment for
`97eee77`; if absent, choose Manual Deploy → Deploy latest commit with main as
its branch and `backend/Dockerfile` as its Dockerfile. Keep the Docker command
blank so the production target's default startup is used.

After Render activates, confirm `/api/coverage` contains 52 documents and six
active domains with `local_preview: false`. Protected readiness must report
`ready: true` and 52 documents. Then test one public synthetic rental/digital
question through Chrome; confirm cited general guidance, appropriate state/model
qualifications and source links. Do not treat the prepared homepage answers or
stored database counts as proof of a working expanded RAG flow.

Release validation: 55 focused tests passed, five DB-dependent cases skipped;
production image builds and passes exact file/hash/corpus-identity verification.
Its network-disabled coverage probe finds all six sections; its read-only local
PostgreSQL readiness probe finds all 52 corpora. The Registration Act snapshot
and three unusable downloads are excluded. State tenancy law, complete amendment
consolidation and independent semantic/legal validation remain outside this
release's verified coverage.

Production Chrome checks confirm 1,040px drawer width, 16px composer text,
full-width fullscreen (1,440px), no page overflow, and a 536.86px conversation
area at 1,440×900. These interface checks made no model requests.
Outside-pointer dismissal completes its 260ms transition, reopening retains the
draft, and the 390×844 mobile viewport has a 390px drawer, 518.95px reading area
and no horizontal overflow.

## Render source-byte correction

The developer's Render build log subsequently identified a build-time failure in
`load_web_guidance`: saved raw HTML hashes differed from their pinned manifests.
Seven committed snapshots had normalized LF endings; the approved originals had
mixed line endings. Extracted visible text still matched, but raw-byte provenance
correctly rejected the altered files. The earlier working-tree Docker build did
not prove that the Git checkout had identical bytes.

Commit `35f5f25` restores those seven exact originals recovered from the previously
verified production image. All nine webpage Git blobs now match their existing
manifest hashes; no metadata, corpus/chunk IDs, source meaning or stored vectors
were changed. The existing `-text` attribute preserves the restored bytes.
`scripts.verify_git_web_snapshots` checks HEAD or the staged index and detects the
old commit's failure. Focused ingestion/release tests: 22 passed. Production Docker
build from a clean Git export passes: 52 snapshots, 471 chunks, 60 public evidence
files, with exact file hashes and corpus identities verified. Render activation
and an expanded hosted answer remain pending until the corrected release is live.
