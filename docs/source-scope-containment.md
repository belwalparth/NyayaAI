# Registration source scope containment

Recorded 7 December 2026. The known Registration snapshot is excluded from new answers. Its original metadata, pinned PDF, extracted records and seven stored vectors remain available for review. This is containment; no replacement has been verified or activated.

## Reason and policy

The snapshot labelled `registration_1908` includes Rajasthan-amendment wording in section 17 while its metadata describes a central source. Trial answers generalized that wording. The scope of an official source must be established independently of its government URL or a matching quotation.

`backend/retrieval/source_scope.py` records the excluded document ID and PDF SHA-256:

```text
bff4051a158d36bd25f7bb8d486dc98bc78d50257f4d17bc18c45a524f4917aa
```

Either identity blocks use in new answers. Renaming the PDF's document ID cannot bypass its hash exclusion. Replacing the bytes under the same document ID does not automatically approve a new source. Restoring coverage requires explicit source review and an accompanying policy change.

## Enforcement

- Local collection loading omits the snapshot; readiness and coverage consequently count 36 active corpus snapshots / 371 chunks. Home & Renting retains the Transfer of Property Act snapshot, with limited-coverage wording.
- Constructing an answer collection containing an excluded source fails before query embedding or generation.
- Evidence assembly rejects excluded source records returned by direct/raw retrieval.
- Shared generation-input preparation rejects manually constructed excluded evidence for both OpenAI span generation and local Ollama generation.
- The chat displays a notice that the Registration source is temporarily unavailable while its state-specific changes are checked. Older coverage responses remain compatible with the frontend contract.

The archive loader and low-level read-only search remain usable for inspecting pinned evidence. That is not permission to generate answers from it. Existing reports, saved answers and archive metadata are not rewritten; they remain historical records. New answer generation cannot rely on the excluded snapshot, including when older assistant prose is present as untrusted conversation context.

## Verification

200 targeted backend checks passed, including source ID/hash aliases, changed document hashes requiring review, direct generation bypass attempts, default hosted coverage, Consumer corrections, API behaviour and disposable PostgreSQL retrieval tests. All 13 frontend checks passed with disposable database schemas; type-checking and lint passed.

The read-only running-system proof is saved in `data/reports/source_scope.verification.json`. It takes the archived section 17 embedding as a deliberately biased query vector. An unrestricted inspection search selects the excluded snapshot first. The active search omits it from corpus IDs, matches and generation evidence. The running API reports 36 snapshots, excludes the document from coverage and passes readiness. All seven archived chunks and vectors remain present. No paid embedding or generation request is made by this probe.

Chrome at `http://localhost:3000` displayed the scope notice through the frontend coverage proxy. The isolated test browser was closed and the local services were left running.

To repeat the source-isolation proof against the configured local API:

```powershell
docker compose exec -T api python -m scripts.verify_source_scope
```

## Remaining limits

This policy addresses the identified snapshot, not every possible jurisdiction error. Other broader snapshots retain their existing review limitations. It does not certify the remaining sources as complete current national law, and broader hosted activation remains disabled.

Historical evaluation fixtures still identify Registration provisions as candidate targets. They have not been silently rewritten to improve old metrics. Old experiment reports cannot be reused against the changed enabled scope; the existing corpus-identity/target preflights stop before paid requests. Any new benchmark needs a versioned target review.

Before restoring Registration coverage, identify a suitable source, verify the selected provisions' jurisdiction and version, then approve its metadata and answer eligibility. Do not merely relabel the existing archive or remove footnotes. Source replacement, re-embedding and the separate retrieval-quality investigation remain outside this containment milestone.

Learning exercise: inspect the alias test in `backend/tests/test_source_scope.py`. Explain why changing only the document ID, or only the PDF hash under the blocked ID, does not restore answer eligibility. Compare that runtime policy with immutable archival provenance.
