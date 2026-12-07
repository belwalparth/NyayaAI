# Automatic need planning and grouped answer trial

Recorded 6 December 2026. The proposed pipeline was tested locally on the existing ten synthetic questions. It is **not ready for live chat**: the revised planner produced valid structures, but retrieval did not improve overall and the central incident/privacy cases still failed. Follow-up on 7 December: the identified Registration snapshot was [excluded from new answers](source-scope-containment.md); permanent source review/replacement remains pending.

## What was tested

`backend/query_planning.py` is an experimental module, not imported by the live API. Pydantic limits a plan to one to three ordered needs. Facts, constraints and need anchors must quote the original question exactly. The model writes search queries; exact anchors do not prove those queries preserve meaning or all material facts.

Each need searches all enabled snapshots. Five total anchor slots are divided by priority: five for one need, three/two for two, or two/two/one for three. Evidence remains associated with its need. Complete parent text and existing Consumer corrections are retained. Broad awareness-context expansion is disabled in this experiment, so unrelated automatic dependencies cannot consume extra space. No separate relevance classifier was implemented; the answer model is instructed to reject evidence for different facts or scope.

One answer request returns a status and cited answer for every need. Existing span, quote, schema and status checks are applied separately; citations outside a need's assigned evidence are rejected. Unit tests demonstrate that one supported answer can coexist with an insufficient-evidence outcome. This does not prove semantic claim support, and strict associations may also need a safe mechanism for sharing relevant evidence across needs.

## Results

| Measurement | Initial prompt | Explicit split and priority prompt |
| --- | ---: | ---: |
| Questions attempted | 10 | 10 |
| Plans passing validation | 7 | 10 |
| Query embedding requests | 7 | 14 |
| Grouped answer requests | 7 | 10 |
| Cases with validated grouped responses | 7 | 8 |
| Candidate target groups included | 7 of 11 evaluated after valid plans | 11 of all 17 |

The initial model kept every accepted question in one need. Three plans failed validation. In two captured drafts, a sole need had priority 2 while the validator required priority 1. The original prompt did not explain that numbering precisely; this was a test-design defect. One captured search also inferred a woman's gender from a spouse relationship, demonstrating why structural validity alone is inadequate. The earliest rejected plan was not captured, so its exact failure cannot be diagnosed from the report.

The revised prompt explicitly defines consecutive priorities and separates practical options from assessing whether a stated constraint can be met. It produced two needs for the three park formulations and the two-part child question, and one for each remaining question. All ten plans validated.

The revised trial included 11 of 17 annotated candidate groups, equal to the prior baseline's inclusion count. These groups are neither semantic answer-quality scores nor proof of legal applicability. The child case found a different statement-recording provision but missed the annotated section 24; target matching cannot by itself determine whether its answer was sufficient.

For the adult-woman park case, both needs returned insufficient evidence. The unspecified-gender and reordered versions failed grouped-answer validation. Their raw rejected answer drafts were not retained, so the exact failing guard is not established; no claim is made that a particular citation check caused either failure. The harness now supports explicit public-synthetic answer-draft capture for future runs, without retrying these cases or altering their recorded outcomes.

The workplace case returned clarification plus cited background, while several simpler questions returned answers. This is not an overall improvement: the key failure remains, and there are relevance and source-scope problems requiring review. In the park plans, supplied adult/gender facts were not consistently carried into focused search wording, which continued to retrieve child/workplace material.

## Source scope problem discovered during review

The pinned Registration PDF's section 17 contains the wording “leases of immovable property for any term” with a footnote identifying a Rajasthan amendment. Its source metadata is `India - Central source; state/local coverage not established`. In both trials, an answer repeated that wording as a general Registration Act requirement without identifying the regional amendment.

This is a focused source-scope defect, not a finding about the law currently applicable in every state. The PDF snapshot is `data/raw/awareness/registration_1908.pdf`, checksum `bff4051a158d36bd25f7bb8d486dc98bc78d50257f4d17bc18c45a524f4917aa`. Resolve the source's applicable jurisdiction and review the selected provisions before using it for national guidance. Its presence in the annotated target set must not be treated as a legally validated national-law target. Existing snapshot/currency notices do not repair an overbroad substantive statement.

No corpus record, source activation or live collection was changed in this testing milestone. Broader coverage remains local-only. Quarantining or correcting this snapshot's use requires a focused follow-up; another broad ingestion batch is not justified.

## Validation and accounting

The relevant planning, generation, citation, API and retrieval checks passed: 150 tests. The final planner-only run passed 19 checks. Coverage includes rejecting invented exact anchors, duplicate or unordered needs, boolean priorities, wrong-need citations, missing outcomes and uncited assurances; mixed outcomes are accepted. Complete Consumer corrections are retained and changed source text is rejected.

Across both sampled trials there were 20 planner requests, 21 query-embedding requests (368 input tokens) and 17 answer requests, with no automatic retries or source embedding requests. One rejected initial plan lacks usage metadata; recorded planning-token totals therefore exclude that request. The reports preserve each attempt and available usage. No actual user's conversation or query vectors were persisted.

These are different prompts sampled once, not a controlled statistical comparison. Planning, context allocation, context expansion, instructions and output schema differ from the earlier baseline. Grouped answers allow up to 2,048 output tokens rather than the baseline's 900; the experiment does not isolate decomposition's effect. No live endpoint, frontend contract, history schema or hosted coverage changed.

## Saved evidence and reproduction

- Initial report: `data/reports/need_planning.trial.json`; original prompt: `data/evaluation/query_plan_prompt_v1.txt`.
- Revised report, including its prompt and hash: `data/reports/need_planning.explicit.trial.json`.
- Fixture and baseline identities are checked against `data/evaluation/retrieval_strategies.json` and the earlier comparison report.
- Runner: `scripts/test_need_planning.py`. From the repository root in PowerShell, use a new report filename; this makes paid requests:

```powershell
docker compose run --rm --no-deps -v "${PWD}/data/evaluation:/app/data/evaluation:ro" api python -m scripts.test_need_planning --live --report data/reports/need_planning.new.trial.json
```

`--resume` skips all previously attempted cases and rejects changed source, fixture or planner-prompt identities. It does not retry rejected answers. Only fixed public synthetic cases enter this runner; its optional draft capture must not be reused as raw logging for real users.

## Decision

Keep this path experimental. First resolve the known source-scope defect. Further retrieval work should verify that focused queries retain material facts and that selected evidence fits each need before spending the answer budget. Review how to share relevant evidence across needs without losing associations. Do not add a production planner or relax citation checks to make these examples appear successful.

Learning exercise: compare the revised `park_woman` plan's exact supplied facts with its actual search queries and returned source labels. Explain why a structurally valid split still failed to retrieve applicable conduct evidence. Then inspect the lease answer and the PDF's amendment footnote: a matching quote does not establish the geographic scope of the claim.
