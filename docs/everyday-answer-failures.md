# Everyday answer refusals - 2026-12-10

Status: diagnosed retrieval failures; no application fix implemented or deployed.
Scope remains everyday Indian legal awareness with cited, useful general guidance.

## Reported behavior

The developer reported the generic insufficient-evidence message for three ordinary
situations: an officer seriously injuring a protest participant, a police officer
requesting a bribe, and meat being served in a dish represented as vegetarian.
These are generalized descriptions; raw user questions and conversation history
are not saved in this document or the machine-readable report.

The expected product behavior is supported practical guidance where evidence permits,
clear limits on unsupported parts and optional material follow-up questions. It must
not invent remedies, promise outcomes or treat every related law as applicable.

## What was actually checked

- Production Render `/api/coverage` returned HTTP 200, 52 snapshots and all six life
  sections, with `local_preview: false`. Expanded coverage is active; that alone
  does not prove answer quality, protected database readiness or account flows.
- A fresh replay used the existing verified public export (52 documents, 469 parent
  sections, 471 chunks and 471 vectors) transferred to Neon on December 9. Export
  SHA-256: `fb933a7b4f1de33a60a03248f10cb585d80d006a043d0e322f814b6ec469ae87`.
- Three query embeddings were generated: 15, 12 and 15 input tokens, totaling 42.
  Inputs were supplied on stdin, not saved. There were zero generation calls,
  source re-embedding calls or database writes. No automatic retries were made.
- Replay calculated exact cosine ranking over that export, converting the query
  vector to float32, and exercised the actual collection context-expansion and
  generation-input preparation functions from the clean-build production image.
  It used Automatic, without history or topic preference. This is an offline
  ranking replay, not a captured historical PostgreSQL query or hosted request.
- API projection, Next.js proxy validation and the answer-rendering code were read.
  No original provider output, HTTP answer payload or per-request internal trace
  was available. Original topic/history are unknown. No fresh generated answer or
  browser answer-rendering test was performed; generation behavior is not proven
  by the retrieval experiment.

The results below apply to the original replay inputs, not necessarily to every
paraphrase of the generalized descriptions above. Similarity is a ranking score,
not confidence that a legal provision applies.

## Retrieval findings

| Case | Top five ranked passages | Evidence problem |
| --- | --- | --- |
| Police force at protest | DV Act section 5; DV Rules 17, 5, 9; BNSS 396 | Four of five concern domestic violence. BNSS 173 and 175 appear only at ranks 15 and 19. Specific police-misconduct complaint guidance is absent from the enabled sources. |
| Bribery demand | BNSS 182, 179, 180, 175, 106 | General investigation rules dominate; section 182 ranks first at 0.5083 but concerns inducement in a different procedural setting. No dedicated anti-corruption source is registered. A high similarity score does not supply the missing bribery guidance. |
| Vegetarian meal containing meat | NCH goods definition; DV Rules 17; NCH grievance FAQ 7; POSH section 12; POSH Rules 9 | Some consumer material is found, but three of five passages are unrelated. Existing NCH complaint-registration FAQ 3 and remedy-limit FAQ 8 are not in the top 20. Merely increasing the final five to twenty would not select those two passages. |

The food replay's top similarity is only 0.2210. The police-force replay's top
similarity is 0.3864. These observations do not justify an arbitrary global cutoff:
the higher-scoring bribery result is also insufficient for the requested action.

## Where the pipeline first breaks

`backend/retrieval/collections.py::search_collections` searches globally for 20
matches, applies only a small optional topic preference and keeps five. It has no
separate relevance/applicability selection for the requested action. No additional
search for a complaint procedure occurs in this path.

`backend/retrieval/supporting_context.py` then expands links based on the selected
document/provision. This preserves useful prerequisites when the initial match is
right, but also propagates a bad match:

- Police-force replay: domestic-violence sections 3 and 12 are added, resulting
  in seven parent passages, most from the wrong scenario.
- Bribery replay: BNSS 181 is added, resulting in six investigation passages.
- Food replay: POSH sections 2 and 9 are added, resulting in seven passages with
  more workplace-harassment context.

This is the first demonstrated failure boundary. More law files or larger context
alone do not establish that useful evidence will be selected.

## Generation and display: what remains uncertain

The current prompt requires evidence for substantive steps and permits cited
background even when a complete answer cannot be established. Supplying mismatched
context makes abstention plausible, but this replay did not measure the model's
decision or establish the prompt as a separate cause.

`backend/api/contracts.py::public_response` retains claims and background.
`frontend/app/api/chat/route.ts` validates and forwards the structured result.
`frontend/components/AnswerView.tsx` displays the generic message when status is
`insufficient_evidence` and separately renders all claims/background it receives.
Code inspection found no evidence that this component hides a useful returned
answer. The reported display is consistent with insufficient-evidence output;
the original API payload was not captured to confirm its contents.

## Proposed next milestone - requires review

1. Evaluate action-focused query reformulation alongside the original query;
   preserve facts, privacy constraints and unknowns. Merge candidates and test
   relevance selection before taking the final evidence set. This is a proposed
   experiment, not a demonstrated fix or a reason to replace vector search.
2. Expand supporting context only after relevance/applicability checks; select
   relevant procedure material without adding query-specific hardcoded answers.
3. Incrementally curate official police-misconduct and anti-corruption complaint
   guidance. For food complaints, first test selection of the existing consumer
   guidance. Do not assert that food-specific legal coverage is complete.
4. Evaluate supported partial answers with clear limits. Keep citation validation,
   source scope, nonbinding/state-law qualifications and no fabricated guidance.
5. Compare these failures and existing successful controls before deployment.
   Measure relevant evidence selection, applicability, cited practical usefulness,
   abstention, latency and cost separately. No threshold or target accuracy is
   claimed from these three examples.

Machine-readable measurements: [refusal trace](../data/reports/everyday-refusals.trace.json).
