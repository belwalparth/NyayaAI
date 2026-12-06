# Comparison of query rewriting decomposition and provision links

Recorded 6 December 2026. The approved local comparison is complete. None of the tested configurations fixed the adult-woman incident/privacy answer, so live chat retrieval remains unchanged.

## Method

The [ten synthetic fixtures](../data/evaluation/retrieval_strategies.json) cover three related adult incident/privacy formulations, child reporting, pressure for money at home, workplace messages, lease registration, complaint refusal, online impersonation and defective goods. Each records constraints, material unknowns and candidate provisions for distinct evidence needs. These annotations are engineering targets, not verified legal conclusions. Privacy guarantees are not represented as covered merely because a general reporting provision is found.

The [comparison script](../scripts/compare_retrieval_strategies.py) searches the same 37 enabled local snapshots with the same embedding model. It compares current vector retrieval, a manually rewritten query and manually decomposed queries, each with and without experimental cross-source links. The links connect selected BNS conduct provisions to BNSS 173 and a lease-registration provision to Registration Act requirements. Both endpoints must be present as pinned enabled records; ambiguous targets are skipped.

Every arm returns at most five anchor chunks and retains existing context expansion. Decomposition takes candidates round robin by subquestion order, retaining their original cosine scores. Experimental links share the existing limit of six added parents and 12,000 added characters; they do not receive extra space. Links are attempted after existing context expansion. This ordering matters: the trial does not measure a policy that prioritizes links before other context.

The queries are handwritten. This measures a small, manually constructed retrieval strategy, not an automated planner's ability to preserve facts or establish priorities. The unchanged generator receives the original question and combined evidence, not a structured plan assigning evidence to individual needs.

## Retrieval results

The [saved report](../data/reports/retrieval_strategies.comparison.json) contains the actual returned provisions, scores, warnings, request-size checks and illustrative answers. A target group counts as included if at least one annotated alternative is present in final evidence.

| Configuration | Included target groups out of 17 | Cases with every annotated group out of 10 | Embedding inputs across the ten questions |
| --- | ---: | ---: | ---: |
| Baseline | 11 | 7 | 10 |
| Baseline plus links | 11 | 7 | 10 |
| Rewritten query | 10 | 6 | 10 |
| Rewritten query plus links | 11 | 7 | 10 |
| Decomposed queries | 13 | 6 | 16 |
| Decomposed queries plus links | 15 | 8 | 16 |

These are inclusion counts on this fixture set, not answer accuracy or complete legal coverage. Three related park examples receive substantial weight in a ten-case sample. In the case with gender unspecified, conduct provisions are only candidates requiring an applicability clarification. The count does not certify their applicability.

Decomposition recovered conduct evidence in all three park cases, but missed the reporting target. Adding links recovered reporting evidence in the unspecified-gender case. It did not recover it in either adult-woman formulation: unrelated child/workplace context had already consumed enough character budget that the complete BNSS 173 passage could not fit. The report records `trial_link_budget_reached` rather than truncating the provision.

Rewriting and decomposition lost an annotated registration target in the lease case; the experimental links recovered it. Baseline links otherwise added no target coverage because relevant anchors were missing or the targets were already present. All 60 evidence sets passed the full generation-request budget check.

## Illustrative answer results

For the fixed adult-woman scenario, the unchanged generator was called once per configuration using saved evidence. All six responses had `insufficient_evidence` status and no claims. One returned cited background about the scope of workplace procedures; it did not give the requested practical reporting answer. No tested configuration resolved the original failure.

Some arms supplied identical evidence but returned different background text. That difference is model variation, not evidence that the links improved the answer. Existing citation and quotation checks passed, while semantic claim support remained explicitly unverified.

## Cost reliability and limitations

The completed retrieval run used 29 unique query embeddings and 556 embedding-input tokens, reusing identical synthetic inputs in memory across arms. The embedding client sends one request per input. A prior failed experiment run also generated those 29 inputs; total comparison embedding usage across both attempts was therefore 58 requests and 1,112 input tokens. No source vectors were regenerated or query vectors persisted.

The first attempt failed because the experiment compared Python tuples directly with PostgreSQL JSON lists. Canonical JSON comparison corrected the representation mismatch while retaining rejection of changed source text. A regression check covers both cases. The initial container execution also required a read-only fixture mount; it failed before provider calls. Final experiment, retrieval, hybrid and context checks: 34 passed using disposable local database schemas.

Six answer requests consumed 59,954 reported input tokens and 577 output tokens. Cache-hit differences and single observations make their timings unsuitable for ranking strategies by speed. Sampled embedding/search times are in the report, but exclude any automatic planning call: no such planner was built. A deployed decomposition system would add both planning risk and latency beyond these measurements.

Parents outside the annotated target set are counted for inspection, not scored as irrelevant: they may contain necessary definitions or qualifications. The target set itself needs human review before it can support a legal-quality benchmark.

## Recommended next milestone

Do not enable generic rewriting, decomposition or provision links on the strength of the aggregate inclusion counts. Decomposition is the most promising tested candidate for recovering missing conduct evidence, but the key answer still fails.

Evaluate a bounded plan that keeps each user need and privacy constraint attached to its evidence through retrieval and answer composition. Prioritize relevant evidence before expanding context, so unrelated child/workplace hits do not consume the budget for the user's reporting need. Keep a supported, clarification or insufficient-evidence outcome for each need instead of treating the whole question as one answerability decision. Establish relevance checks and review the small fixture set before introducing a production planner or selecting a model.

This next milestone remains subject to review. Existing source/citation safeguards and the local-only restriction on broader sources remain in place. Another law-ingestion batch is not justified by these retrieval results.

## Reproduction

From PowerShell at the repository root, with local services configured and the preview enabled:

```powershell
docker compose run --rm --no-deps -v "${PWD}/data/evaluation:/app/data/evaluation:ro" api python -m scripts.compare_retrieval_strategies --live
```

This makes paid query-embedding requests and replaces the comparison report. To reconstruct saved pinned evidence and inspect the illustrative generation step without new embeddings, use `--reuse-report --generate-case park_woman`; already recorded generation results are skipped. Changed fixture hashes, corpus IDs or embedding models prevent report reuse.

Learning exercise: compare `park_woman` and `park_unknown` in the report. Explain why the same conduct-to-reporting link fits in one evidence budget but not the other, and why finding a reporting provision still does not establish anonymity. Keep this exercise offline; it needs no new API calls.
