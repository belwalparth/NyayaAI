"""Expand retrieved Consumer Act context with separately reviewed supporting sources."""

from dataclasses import asdict, replace
import json

from backend.retrieval.corpus import Corpus, RetrievalError
from backend.retrieval.search import SearchResult


def expand_consumer_context(result: SearchResult, original: Corpus,
                            updates: tuple[Corpus, ...]) -> SearchResult:
    """Add linked sources within selected snapshots; never overwrite historical text."""
    selected = set(result.corpus_ids)
    allowed = {original.corpus_id, *(c.corpus_id for c in updates)}
    if not selected <= allowed:
        raise RetrievalError("Consumer context contains an unreviewed snapshot.")
    available = {p.section_id: asdict(p) for c in (original, *updates)
                 if c.corpus_id in selected for p in c.sections}
    for p in result.parent_sections:
        if p["section_id"] not in available or json.dumps(p, sort_keys=True) != json.dumps(available[p["section_id"]], sort_keys=True):
            raise RetrievalError("Retrieved Consumer context differs from validated source records.")
    related = set()
    for p in result.parent_sections:
        if p["source"]["document_id"] == "consumer_protection_act_2019_gazette":
            related.add(p["section_number"])
    expanded = {p["section_id"]: p for p in result.parent_sections}
    for p in available.values():
        is_original = p["source"]["document_id"] == "consumer_protection_act_2019_gazette"
        if not is_original and related.intersection(p.get("applies_to", ())):
            expanded.setdefault(p["section_id"], p)
    warnings = set(result.warnings) | {"coverage_not_exhaustive"}
    if len(expanded) > len(result.parent_sections):
        warnings.add("linked_consumer_sources_added")
    return replace(result, parent_sections=tuple(expanded.values()), warnings=tuple(sorted(warnings)))
