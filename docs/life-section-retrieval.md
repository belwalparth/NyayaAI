# Life sections and supporting evidence

The API validates the chosen section before any paid request, but passes **all enabled collections** to retrieval. As of 7 December 2026, local preview enables 36 snapshots / 371 chunks; the known Registration snapshot's seven chunks remain archived but excluded pending jurisdiction review. The default hosted configuration still enables only the reviewed Consumer collection. A section cannot activate another source. See [source scope containment](source-scope-containment.md).

Data flow: question and recent user context → one query embedding → global cosine search → up to 20 candidate chunks → five ranked chunks → complete parent provisions → Consumer update links and bounded supporting provisions → existing span/citation validation → readable answer.

For a selected section, candidate ranking adds 0.01 to its sources' cosine score. Automatic adds nothing. This small engineering preference can change close results but cannot exclude another section. Stored/displayed similarities remain the original cosine values; they are not probabilities of legal correctness. Ties use chunk IDs. No classifier, new dependency, source embeddings or persistent question cache is added.

`backend/retrieval/supporting_context.py` holds explicit document/provision dependencies. Examples include definitions and complaint routes for POSH, definitions/reporting/statement procedure for POCSO, lease definition/notice/agricultural-lease qualification, and linked digital-evidence provisions. These are source relationships, independent of the user's wording. Existing DV and BNS links use the same mechanism.

Links require an enabled record with the same document ID and PDF checksum. Expansion reads complete pinned text, never invented summaries. It does not recurse. A breadth-first pass adds at most six parents / 12,000 characters beyond existing evidence; whole provisions that do not fit are skipped with a warning. Missing dependencies also produce a warning. Existing Consumer instrument expansion remains separate and unchanged.

Limits: these curated relationships are incomplete. Unrelated search hits can still appear and gain context. A low-ranking relevant document can fall outside the candidate pool. Rules-only hits do not automatically locate a principal Act. Budgets can leave useful dependencies absent. None of these checks establishes legal applicability, complete current-law coverage or semantic claim support; the generator must still clarify or abstain when the supplied evidence is insufficient. Broader source snapshots remain restricted to local preview.

To inspect engineering behaviour, run targeted tests and explicitly opt into the eight public synthetic query probes with `python -m scripts.check_life_section_retrieval --live` inside the local API runtime. The report stores source labels and scores, not actual user conversations. Evidence inclusion is not an answer-quality score.

Small learning exercise: compare the same workplace question under Automatic and Shopping & Services. Explain why POSH can be retrieved in both. Then temporarily remove its section 9 record in a unit-test fixture: the supporting-context check must flag the missing dependency without fetching an unenabled record or manufacturing complaint steps. Do not modify or re-embed the actual corpus for this exercise.
