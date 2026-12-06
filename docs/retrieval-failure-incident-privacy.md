# Retrieval failure for incident and privacy questions

Recorded 6 December 2026. Status: reproduced locally; fix pending. The [completed strategy comparison](retrieval-strategy-comparison.md) improved some evidence-inclusion counts but did not resolve the key adult-woman answer. It supersedes speculation about a winning retrieval approach below.

NyayaAI can refuse an everyday question even when useful conduct and police-reporting provisions are already indexed. A question combining an incident, next steps and a wish for anonymity retrieved mostly material for different circumstances. The refusal avoided an unsupported answer, but left the person without useful guidance.

## Reproduction and evidence

Use the public synthetic cases in [the hybrid comparison script](../scripts/compare_awareness_hybrid.py), rather than storing an actual user's sensitive question or conversation. One case concerns an adult subjected to unwanted touching by a stranger in a public garden who wants to report without revealing their identity. A second specifies an adult woman.

The local corpus contains BNS sections 74/75 and BNSS section 173. These are evidence candidates, not an automatic legal conclusion: applicability depends on the provision and facts. Their availability does not establish an anonymous reporting route or a general confidentiality guarantee.

The [saved trial results](../data/reports/awareness_hybrid.trial.json) compare the same query vectors across all 37 enabled corpus snapshots:

| Retrieval method | Observed result in both adult incident and privacy cases |
| --- | --- |
| Vector only, five returned chunks | Missed BNS 74/75 and BNSS 173; retrieved workplace, child-protection or other privacy material. |
| Hybrid, five candidates per method | Still missed those provisions and added unrelated results. |
| Hybrid, 20 candidates per method | Still missed those provisions; promoted workplace-confidentiality and child-protection material. |

Hybrid uses PostgreSQL English full-text search and equal-weight reciprocal rank fusion with `k=60`. It improved evidence inclusion in the separate home-pressure and workplace examples, but did not solve the reported failure. The trial used four synthetic query embeddings and no generation requests. All modes passed source-record and generation-input validation; 34 hybrid, database and context tests passed. Those checks establish engineering behaviour, not legal accuracy.

A separate synthetic diagnostic generated an insufficient-evidence response from the wrong source set. Rephrasing the incident without the anonymity concern recovered BNS 75; a separate reporting/privacy query still missed BNSS 173. These exploratory diagnostics were not saved as a repeatable benchmark, so splitting the question is a candidate approach, not a demonstrated fix.

## Diagnosis and limits

The confirmed failure is evidence selection: useful indexed provisions did not reach the answer stage. Searching all enabled life sections did not prevent it. Supporting-context links cannot recover a missing document unless an appropriate anchor is retrieved or a separate source relationship identifies it.

Likely contributors are the gap between everyday descriptions and statutory wording, competing incident and privacy concerns in one query, and keyword matches that are frequent but contextually unsuitable. The trials do not isolate the causal contribution of each. Combining two rankings does not repair evidence absent from their useful candidates.

Answering also needs improvement: uncertainty about one requested aspect should not automatically discard independently supported information. Identity protection, confidentiality and anonymity must remain distinct; a provision about one setting cannot establish a promise for another. Missing age or other material facts must lead to an appropriate clarification rather than an assumed legal category.

## Query decomposition and priority

The user's revised direction is to break the question into its actual needs and address them in priority order. This supersedes the proposed addition of document relationships as the main fix. The unit of planning is a user need, not an Act or a retrieved document.

Represent the requested goal, supplied facts, constraints and material unknowns before forming a small ordered set of subquestions. For the synthetic incident/privacy example, separate the request for practical options from the concern about revealing identity, and retrieve the applicable conduct information needed to explain those options. Do not assume that asking for help means consenting to a formal complaint.

Priority comes from the user's explicit goal and constraints. Address immediate danger first when the supplied facts indicate it; do not invent an emergency. Then give the most useful supported response to the main request, with necessary conditions beside it. An explicit anonymity preference constrains every suggested option and deserves a direct response near the beginning. Other background comes later. Privacy is not automatically a lower-priority subquestion because it appears last in a sentence.

Retrieve evidence separately for each subquestion while preserving shared facts and constraints. Keep each result associated with the need it addresses, reserve a bounded evidence budget for each, and deduplicate shared sources. Pooling everything back into one undifferentiated ranking could recreate the failure. Rewriting must not infer age, gender, offence, workplace setting or reporting preferences, and a rewritten query must never become legal evidence.

Each subquestion needs an explicit outcome: supported information, a focused clarification, or an explanation of insufficient evidence. Retain independently supported information when another part is unresolved. Where an option's suitability depends on the unresolved privacy constraint, explain that dependency rather than presenting the option as meeting the user's request. Never turn missing anonymity evidence into a guarantee or a blanket claim that anonymous options are impossible.

## Proposed next milestone

1. Build a small regression set and manually specify the expected user needs, constraints, priority order and material unknowns. Cover incident-only wording, incident plus privacy, reversed clause order, adult/child variants, missing facts and unrelated scenarios.
2. Evaluate bounded, fact-preserving decomposition and per-subquestion retrieval against those expectations. Inspect evidence relevance and coverage for each need, using current vector search and the saved hybrid baseline. Earlier manual splitting recovered only part of the evidence; decomposition still needs to demonstrate the full improvement.
3. Compose a concise answer in priority order, preserving the user's constraints, source citations and qualifications. Use clarification or abstention for the specific unresolved need. Keep implementation details out of the user's answer.
4. Test for omitted or invented needs, lost privacy constraints, wrong adult/child scope, unsupported assurances and useful guidance discarded because another part is unsupported. Track extra model calls, latency and evidence size; keep the approach small enough for everyday queries.
5. Verify the local chat end to end before enabling a retrieval change. Additional document-link rules are not part of this proposed fix.

Completion requires correct decomposition and priority, relevant evidence for each supported need, explicit limits for unresolved needs, and no material regression on existing everyday scenarios. Source inclusion alone is insufficient acceptance evidence. Reordering the same question must not silently change its important facts or constraints.

Keep the current corpus and architecture for this milestone. Add sources only if a focused review establishes an actual coverage gap. Hybrid remains an available experiment; it is not enabled in chat. Broader hosted coverage remains disabled. Implementation requires approval under the repository workflow.
