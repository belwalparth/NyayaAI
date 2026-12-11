# Per-question evidence attribution - Phase 1

These are existing public synthetic fixtures. A missing annotated target is not automatically an incorrect answer; alternative official evidence may support it. Candidate-only and anonymity annotations retain their original limits. A first gap recovered by expansion is not a permanent loss.

| Suite / case | Target group and alternatives | Best broad chunk rank | Top 20 | Final 5 | Expanded | Source spans | Cited | Attribution |
| --- | --- | ---: | --- | --- | --- | --- | --- | --- |
| cross_domain_10 / park_woman | conduct: bns_2023: Section 74; bns_2023: Section 75 | 22 | no | no | no | no | no | candidate_top20_target_missing |
| cross_domain_10 / park_woman | reporting: bnss_2023: Section 173 | 12 | yes | no | no | no | no | final_top5_target_missing |
| cross_domain_10 / park_unknown | conduct_candidates_only: bns_2023: Section 74; bns_2023: Section 75 | 31 | no | no | no | no | no | candidate_top20_target_missing |
| cross_domain_10 / park_unknown | reporting: bnss_2023: Section 173 | 10 | yes | no | no | no | no | final_top5_target_missing |
| cross_domain_10 / park_reordered | conduct: bns_2023: Section 74; bns_2023: Section 75 | 7 | yes | no | no | no | no | final_top5_target_missing |
| cross_domain_10 / park_reordered | reporting: bnss_2023: Section 173 | 19 | yes | no | no | no | no | final_top5_target_missing |
| cross_domain_10 / child_reporting | reporting: pocso_2012: Section 19 | 3 | yes | yes | yes | yes | yes | target_retained_and_cited |
| cross_domain_10 / child_reporting | statement: pocso_2012: Section 24 | 5 | yes | yes | yes | yes | yes | target_retained_and_cited |
| cross_domain_10 / home_pressure | definition: domestic_violence_2005: Section 3 | 16 | yes | no | yes | yes | yes | recovered_by_existing_expansion |
| cross_domain_10 / home_pressure | help: domestic_violence_2005: Section 5; domestic_violence_2005: Section 12 | 14 | yes | no | yes | yes | yes | recovered_by_existing_expansion |
| cross_domain_10 / workplace | definition: posh_2013: Section 2 | 6 | yes | no | yes | yes | yes | recovered_by_existing_expansion |
| cross_domain_10 / workplace | complaint: posh_2013: Section 9 | 2 | yes | yes | yes | yes | yes | target_retained_and_cited |
| cross_domain_10 / rent | lease_registration: transfer_property_1882: Section 107 | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| cross_domain_10 / rent | registration_requirements: registration_1908: Section 17 | absent/excluded | no | no | no | no | no | policy_excluded_target |
| cross_domain_10 / police_refusal | escalation: bnss_2023: Section 173 | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| cross_domain_10 / digital_impersonation | impersonation: it_2000: Section 66D; bns_2023: Section 319 | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| cross_domain_10 / consumer_refund | remedies: consumer_protection_act_2019_gazette: Section 39 | 10 | yes | no | no | no | no | final_top5_target_missing |
| everyday_14 / deposit_scope | candidate: model_tenancy_2021: Model clause 11 * | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / deposit_details | candidate: model_tenancy_2021: Model clause 11 * | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / rental_repairs | candidate: model_tenancy_2021: Model clause 15 * | 2 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / rental_entry | candidate: model_tenancy_2021: Model clause 17 * | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / online_returns | candidate: consumer_ecommerce_2020: 2020 E-Commerce Rule 6* | 13 | yes | no | no | no | no | final_top5_target_missing |
| everyday_14 / consumer_grievance | candidate: nch_help: NCH grievance FAQ* | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / bank_otp | candidate: cyber_financial_fraud: (any reviewed unit)* | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / cyber_reporting | candidate: cyber_reporting_guidance: (any reviewed unit)* | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / social_impersonation | candidate: cyber_social_media: (any reviewed unit)* | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / workplace_online | candidate: women_workplace_guidance: SHe-Box* | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / violence_support | candidate: women_support_guidance: One Stop Centre* | 11 | yes | no | no | no | no | final_top5_target_missing |
| everyday_14 / legal_aid_application | candidate: nalsa_legal_aid: Applying* | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / digital_licence | candidate: motor_digital_guidance: (any reviewed unit)* | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |
| everyday_14 / emergency_help | candidate: police_emergency_guidance: (any reviewed unit)* | 1 | yes | yes | yes | yes | yes | target_retained_and_cited |

`*` means the existing suite uses a provision prefix. All ranks are chunk ranks from the same exact vector ordering, not a parent-grouped experiment.

| Suite / case | Unique seed parents | Expanded parents | Generation evidence | Spans | Final answer status |
| --- | ---: | ---: | ---: | ---: | --- |
| cross_domain_10 / park_woman | 5 | 9 | 9 | 24 | insufficient_evidence |
| cross_domain_10 / park_unknown | 5 | 7 | 7 | 14 | insufficient_evidence |
| cross_domain_10 / park_reordered | 5 | 9 | 9 | 24 | insufficient_evidence |
| cross_domain_10 / child_reporting | 5 | 6 | 6 | 16 | answered |
| cross_domain_10 / home_pressure | 5 | 8 | 8 | 17 | answered |
| cross_domain_10 / workplace | 5 | 6 | 6 | 14 | answered |
| cross_domain_10 / rent | 5 | 6 | 6 | 9 | answered |
| cross_domain_10 / police_refusal | 5 | 10 | 10 | 27 | answered |
| cross_domain_10 / digital_impersonation | 5 | 5 | 5 | 9 | answered |
| cross_domain_10 / consumer_refund | 5 | 5 | 5 | 6 | answered |
| everyday_14 / deposit_scope | 5 | 8 | 8 | 17 | answered |
| everyday_14 / deposit_details | 5 | 9 | 9 | 19 | needs_clarification |
| everyday_14 / rental_repairs | 5 | 8 | 8 | 17 | answered |
| everyday_14 / rental_entry | 5 | 9 | 9 | 23 | needs_clarification |
| everyday_14 / online_returns | 5 | 6 | 6 | 10 | answered |
| everyday_14 / consumer_grievance | 5 | 7 | 7 | 12 | answered |
| everyday_14 / bank_otp | 5 | 5 | 5 | 8 | answered |
| everyday_14 / cyber_reporting | 5 | 5 | 5 | 8 | answered |
| everyday_14 / social_impersonation | 5 | 5 | 5 | 5 | answered |
| everyday_14 / workplace_online | 5 | 5 | 5 | 15 | answered |
| everyday_14 / violence_support | 5 | 7 | 7 | 16 | answered |
| everyday_14 / legal_aid_application | 5 | 5 | 5 | 6 | answered |
| everyday_14 / digital_licence | 5 | 5 | 5 | 18 | answered |
| everyday_14 / emergency_help | 5 | 8 | 8 | 13 | answered |

All 24 runs retained claims/background through API projection and preserved the provider-selected status. No target was lost during parent deduplication, evidence construction or source-span construction. No generation validation failure occurred. Semantic claim support remains unverified.

Full stage identities/text checksums and per-call timing are in `data/reports/rag-recovery/baseline-retrieval.json`; generated synthetic answers, source references and usage are in `baseline-generation.json`.
