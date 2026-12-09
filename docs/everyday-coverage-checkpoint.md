# Everyday coverage expansion checkpoint — paused 2026-12-07

**Resumed 2026-12-09:** the user requested indexing the saved progress. The usable batch is now indexed and connected locally; see [everyday local index](everyday-local-index.md) and the latest Plan entry. The text below preserves the historical pause state and research findings.

User requested a substantial everyday-coverage increase, then explicitly asked to save and stop for low context. Do not resume source/index/model work until asked. This is partial work, not a completed milestone or a claim that the local deposit question is fixed.

## Confirmed diagnosis and baseline

Local corpus preview is enabled. The rental collection contains only `transfer_property_1882`, sections 105, 106, 107, 108, 109, 111–117. Inspection found no security-deposit phrases in these excerpts. No Model Tenancy Act was active. The running API was restarted in the previous milestone with general-guidance prompt version 7. That milestone is commit `f302afa`, saved on `frontend-life-sections`, and is not deployed. It implements Enter submission, immediate pending-question display/scrolling and optional context wording. One Consumer smoke check passed; renting was not covered by that check.

The last production frontend is commit `3abc96e`, deployment `dpl_9nUmGMXCcmVgbnFgzrDrsr9RSGRs`, at `https://nyaya-ai-brown.vercel.app`. Production custom chat remains Consumer only. Active local baseline is 36 snapshots / 371 chunks. The seven excluded Registration vectors remain archived; do not restore that state-amended snapshot.

## Acquired source files (not indexed)

All 19 files are in `data/raw/everyday/`:

| File | Source |
| --- | --- |
| `model_tenancy_2021.pdf` | https://cdnbbsr.s3waas.gov.in/s3ac1ad983e08ad3304a97e147f522747e/uploads/2025/02/20250424706312871.pdf |
| `consumer_ecommerce_2020.pdf` | https://consumeraffairs.gov.in/public/upload/files/E%20commerce%20rules_1732703966.pdf |
| `consumer_ecommerce_corrigendum.pdf` | https://consumeraffairs.gov.in/public/upload/files/Corrigendum%20to%20e%20commerce%20rules_1732704181.pdf |
| `consumer_ecommerce_2021.pdf` | https://consumeraffairs.gov.in/public/upload/files/Consumer%20Protection%20(E-Commerce)%20(Amendment)%20Rules,%202021_1732704241.pdf |
| `consumer_ecommerce_2026.pdf` | https://consumeraffairs.gov.in/public/upload/files/E%20Commerce%20Amendment%20Rules%202026_1789127949.pdf |
| `cyber_financial_fraud.pdf` | https://www.consumerhelpline.gov.in/public/assets/docs/cyber-crime-faqs/Financial%20Fraud%20Brochures%20final%2001.pdf |
| `cyber_job_fraud.pdf` | https://www.consumerhelpline.gov.in/public/assets/docs/cyber-crime-faqs/Job%20Fraud%20Brochure%20Final%2002.pdf |
| `cyber_matrimonial_fraud.pdf` | https://www.consumerhelpline.gov.in/public/assets/docs/cyber-crime-faqs/Matrimonial%20fraud%20brochure%20final%2003.pdf |
| `cyber_social_media.pdf` | https://www.consumerhelpline.gov.in/public/assets/docs/cyber-crime-faqs/Safe%20Use%20of%20social%20Media%20Platform%20Brochure%20final%2004.pdf |
| `cyber_reporting_manual.pdf` | https://cybercrime.gov.in/UploadMedia/CitizenManualReportOtherCyberCrime.pdf |
| `tenancy_scope.html` | https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=1779681&lang=1&reg=3 |
| `nch_consumer_faq.html` | https://www.consumerhelpline.gov.in/public/knowledgebasedetails/Consumer%20Protection%20Act%202019 |
| `nch_help.html` | https://www.consumerhelpline.gov.in/public/about |
| `motor_digital_guidance.html` | https://www.pib.gov.in/PressReleasePage.aspx?PRID=1595070&lang=2&reg=3 |
| `cyber_reporting_guidance.html` | https://www.pib.gov.in/PressReleasePage.aspx?PRID=2226441&lang=1&reg=1 |
| `women_support_guidance.html` | https://www.pib.gov.in/PressReleasePage.aspx?PRID=2203027&lang=1&reg=3 |
| `women_workplace_guidance.html` | https://www.pib.gov.in/PressNoteDetails.aspx?ModuleId=3&NoteId=157323&id=157323&lang=1&reg=3 |
| `nalsa_legal_aid.html` | https://nalsa.gov.in/legal-aid/ |
| `police_emergency_guidance.html` | https://www.mha.gov.in/index.php/hi/nirbhayaerss-section |

Acquisition is not legal/current-law verification. Successful files were downloaded by PowerShell with normal TLS verification. The API's raw-source bind mount is intentionally read-only; attempted writes through `docker exec` failed and did not modify sources. Do not disable certificate checks to work around failed sites. Several proposed RTI, dowry, Good Samaritan PDF, digital-document circular and revised POSH-handbook downloads failed; these were not acquired. The Tamil Nadu FAQ download also failed.

## Source findings to preserve

- The 2021 model is 28 physical pages / approximately 57,606 extracted characters. Physical page 4 explicitly contains the model title and State/UT placeholders in clause 1; clauses 1–3 define its scope/exclusions. Clause 11 spans physical pages 8–9 and describes the two-month residential/six-month non-residential model deposit limits and refund after deductions. It is a nonbinding model, not automatic national tenancy law. Include scope evidence with numerical model guidance; do not give an individual payment verdict without relevant state/UT law and facts.
- The original MoHUA 2021 URLs return 404. The acquired official government archive is a 2021 text. A separate 63-page government PDF discovered during research is a **2020 draft**, not a replacement; it was not acquired and must not be relabelled 2021.
- E-commerce base/corrigendum/2021/2026 PDFs are 11/1/2/7 pages with machine-readable text. Select complete English legal units and retain applicable later amendments; the 2021 instrument changes rule 4(1), while the 2026 instrument changes additional provisions including rule 5. Review all before answering current rules. Reuse the bounded supporting-context mechanism where needed.
- Financial-fraud brochure: 10 pages, approximately 9,764 extracted characters, potentially mixed image/text. The job-fraud brochure has five pages with zero extracted text. The downloaded reporting manual has one page with zero text, so it cannot establish usable manual coverage. Matrimonial/social-media extraction quality is not yet inspected. Exclude image-only files from activation unless extraction/OCR is actually completed and checked; no OCR dependency was added.
- NCH consumer FAQ contains stale jurisdiction and fee figures. Exclude question 10 and fee tables/questions 42/45; existing primary Consumer updates remain authoritative for their relevant provisions. Questions 3–7, 11–14, product-liability questions 25–34, filing/mediation/advocate questions 35–41 and relief question 43 may help, subject to review and qualifications. Avoid stripping conditions from self-employment, product-liability or mediation explanations.
- NCH help page distinguishes pre-litigation grievance assistance from a guaranteed remedy, explains docket/status tracking and mentions 1915. Use complete Q&A units.
- PIB tenancy scope release 1779681 explicitly says states/UTs govern tenancies through their respective rental laws and should adopt the model through legislation. It is essential scope evidence.
- PIB digital-document release 1595070 describes DigiLocker/mParivahan and rule 139; distinguish authenticated records from arbitrary photos. PIB releases duplicate their article in hidden/share content: select only one article, excluding navigation/footer and duplicated copy.
- PIB cyber release 2226441, dated 11 February 2026, describes NCRP and 1930; avoid embedding irrelevant incident statistics as guidance.
- NALSA page provides free legal consultation, eligibility qualifications, where to approach, application options, supporting documents, no application fee and assistance for people who cannot write. Avoid importing stale state income tables.
- Women's support release 2203027 includes unrelated mental-health passages and inconsistent programme statistics. Select only complete practical One Stop Centre/ERSS/Women Helpline units, not the entire page. Workplace release 157323 describes IC/LC and SHe-Box; retain primary POSH definitions/timing qualifications and do not infer universal anonymity.

## Partial code saved

`backend/ingestion/web_guidance.py` is a new, unfinished reader using standard-library HTMLParser. It strips script/style/noscript/template/svg content, normalises visible-text spacing, checks official HTTPS URLs/raw checksum/extracted-text checksum/unit offsets, and produces the existing Corpus/SupportingSection/SupportingChunk types. Web excerpts have empty PDF page spans, not fabricated pages. It expects `data/raw/everyday/web.manifest.json`, which **does not exist yet**. It is not registered in local collections and has no tests yet. Review validation thoroughly, including malformed HTML, metadata/offset tampering, path escapes, empty units and duplicate identities. Remove unused imports during cleanup.

Span prompt on disk is now version 8, with nonbinding-model/state-scope instructions and dated official guidance permitted for practical help/portal routes. Local Ollama prompt is aligned. This batch's prompt edits are untested and not loaded by a restarted API. Existing citation/abstention rules remain. `AnswerView.tsx` was changed to avoid adding a PDF page fragment for sources with no PDF pages, and to label such sources Official webpage; that change is also untested and not rebuilt locally.

No manifests, new embeddings, indexing, public activation, database migration, service restart, model calls, deployment or completed tests occurred for this expansion. The previous milestone's 110 backend / 14 frontend passing checks do not validate this unfinished batch.

## Resume sequence

1. Review the acquired sources and pin checksums/source metadata. Build exact PDF provision boundaries (not arbitrary pages when a legal unit crosses pages) and complete HTML Q&A/paragraph boundaries. Keep historical manifests immutable; add new batch manifests.
2. Validate the webpage reader and citation rendering. Use existing PDF ingestion for PDFs. Keep source text untrusted and scope/version limits explicit. Register new material only under the existing local-preview switch; preserve hosted Consumer-only behaviour and Registration exclusion.
3. Preflight input tokens, import/index only missing vectors using existing database/indexing code, record actual counts and paid usage. Keep vectors in pgvector; do not claim an in-memory vector cache. No new framework or architecture is needed.
4. Restart local API only after manifests and embeddings validate. Test actual ordinary questions across all six life areas: deposits (including missing state, specific state and false nationwide-cap requests), rental repairs/entry/agreement, online returns/grievance, cyber fraud/reporting, workplace complaints/support, driving documents, legal-aid applications. Check retrieval and generated answers separately; more vectors alone is not success.
5. Update Plan with actual counts/checks/limits, commit only task files and push the review branch. Preserve user's unrelated staged PDFs and `nyaya-session.md`; never include the transcript as collateral. Stop for review before deployment.
