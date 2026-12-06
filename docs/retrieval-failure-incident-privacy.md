# Retrieval failure for incident and privacy questions

Recorded 6 December 2026. Status: reproduced locally; fix pending.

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

## Proposed next milestone

1. Preserve a small regression set covering incident-only wording, incident plus reporting/privacy, adult and child variants, missing material facts and unrelated scenarios. Check evidence relevance and unsupported assurances, not just whether an answer appears.
2. Compare fact-preserving query reformulations for the incident and requested action. Inspect candidate ranks before adding an automatic query planner. Do not infer age, gender, offence, workplace setting or reporting preferences during rewriting. Measure any extra model cost and latency.
3. Evaluate bounded links from retrieved conduct provisions to relevant reporting procedures across enabled sources. Require pinned source identities and applicable scope; attach complete qualifying text. Avoid a rule matching one reported question or adding police procedures to every criminal-law result.
4. Preserve cited information for supported aspects and explain the unresolved privacy aspect specifically. Use the existing cited-background facility where appropriate; keep clarification and abstention safeguards. Never turn absent anonymity evidence into either a guarantee or a blanket claim that anonymous options are impossible.
5. Compare the candidate change with current vector retrieval and the saved hybrid baseline. Verify the local chat end to end before enabling a retrieval change.

Completion requires appropriate conduct and reporting evidence where facts support it, correct handling of adult/child scope, explicit limits on anonymity claims, retained useful supported information, and no material regression on the existing everyday scenarios. Source inclusion alone is insufficient acceptance evidence.

Keep the current corpus and architecture for this milestone. Add sources only if a focused review establishes an actual coverage gap. Hybrid remains an available experiment; it is not enabled in chat. Broader hosted coverage remains disabled. Implementation requires approval under the repository workflow.
