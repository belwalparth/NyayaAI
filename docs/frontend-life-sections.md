# Frontend life sections

The homepage offers six life areas with six prepared answers each. `frontend/lib/life-sections.ts` contains the questions, answer paragraphs, official-source references and scope notes. `LifeExplorer` selects from this catalogue in browser memory; opening a prepared answer makes no chat request. The follow-up button opens the existing chat with the question prefilled and selects its topic only when backend coverage permits it.

`LoadingInfo` reuses catalogue entries during a pending custom answer. These facts are explicitly separate from the requested answer. The animation is indeterminate; another-fact selection is manual. Reduced-motion preferences disable decorative animation. Loading completion was checked with a synthetic delayed browser response, not a live legal generation request.

Maintain qualifications alongside each answer. Check official sources when updating text and keep the source-note date honest; it is not legal certification. In particular, tenancy rules depend on state/UT law and the Model Tenancy Act is a model, not a universally applicable national tenancy law. Static FAQs do not activate new RAG sources or override the quarantined Registration snapshot.

Verification is recorded in `data/reports/frontend_life_sections.verification.json`. Automated checks establish catalogue consistency and UI behaviour, not legal correctness. Local broader coverage and default hosted Consumer-only coverage remain distinct. Production deployment and final human review of prepared guidance are pending.
