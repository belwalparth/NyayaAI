"""Experiment invariants: fair evidence budgets, enabled targets and no fake scores."""

from dataclasses import asdict, replace
import json

import pytest

from backend.retrieval.collections import _local_collections
from backend.retrieval.search import Match, SearchResult
from backend.retrieval.source_scope import exclusion_reason
from scripts.compare_retrieval_strategies import FIXTURES, add_trial_links, key, select_needs, summarize


def test_round_robin_preserves_need_priority_deduplicates_and_retains_scores():
    parents = tuple({"section_id": name} for name in "abc")
    matches = tuple(Match("enabled", {"chunk_id": name, "parent_section_id": name}, score)
                    for name, score in zip("abc", (0.9, 0.8, 0.7)))
    first = SearchResult(("enabled",), "synthetic-test", "fixture", matches[:2], parents[:2], ())
    second = replace(first, matches=(matches[2], matches[0]), parent_sections=(parents[2], parents[0]))
    selected = select_needs([first, second], limit=3)
    assert selected.matches == (matches[0], matches[2], matches[1])
    assert selected.parent_sections == (parents[0], parents[2], parents[1])
    with pytest.raises(ValueError, match="same enabled scope"):
        select_needs([first, replace(second, corpus_ids=("other",))])


@pytest.fixture(scope="module")
def enabled():
    corpora = {c.corpus_id: c for g in _local_collections() for c in g.corpora}
    return {p.section_id: asdict(p) for c in corpora.values() for p in c.sections}


def test_historical_targets_are_enabled_or_explicitly_excluded(enabled):
    cases = json.loads(FIXTURES.read_text(encoding="utf-8"))["cases"]
    present = {key(p) for p in enabled.values()}
    assert len(cases) == len({c["id"] for c in cases}) == 10
    for case in cases:
        assert 1 <= len(case["queries"]) <= 3
        assert all(tuple(target) in present or exclusion_reason(target[0], "")
                   for group in case["targets"].values() for target in group)
        assert case["constraints"]
    unknown = next(c for c in cases if c["id"] == "park_unknown")
    assert "Do not infer gender" in unknown["constraints"]
    assert unknown["unknowns"] and unknown["unresolved"]
    assert ("registration_1908", "Section 17") not in present


def anchor_result(enabled, anchor_key):
    parent = next(p for p in enabled.values() if key(p) == anchor_key)
    return SearchResult(("test-enabled-scope",), "synthetic-test", "fixture", (), (parent,), ())


def test_links_need_anchor_and_unique_enabled_target(enabled):
    seed = anchor_result(enabled, ("bns_2023", "Section 75"))
    expanded = add_trial_links(seed, seed, enabled)
    assert {key(p) for p in expanded.parent_sections} == {("bns_2023", "Section 75"), ("bnss_2023", "Section 173")}
    restricted = {i: p for i, p in enabled.items() if key(p) != ("bnss_2023", "Section 173")}
    missing = add_trial_links(seed, seed, restricted)
    assert missing.parent_sections == seed.parent_sections
    assert "trial_link_missing_or_ambiguous" in missing.warnings
    irrelevant = anchor_result(enabled, ("posh_2013", "Section 16"))
    assert add_trial_links(irrelevant, irrelevant, enabled).parent_sections == irrelevant.parent_sections


def test_links_share_context_budget_and_never_truncate_text(enabled, monkeypatch):
    seed = anchor_result(enabled, ("bns_2023", "Section 75"))
    monkeypatch.setattr("scripts.compare_retrieval_strategies.MAX_ADDED_CHARACTERS", 1)
    result = add_trial_links(seed, seed, enabled)
    assert result.parent_sections == seed.parent_sections
    assert "trial_link_budget_reached" in result.warnings
    monkeypatch.setattr("scripts.compare_retrieval_strategies.MAX_ADDED_CHARACTERS", 12_000)
    monkeypatch.setattr("scripts.compare_retrieval_strategies.MAX_ADDED_PARENTS", 1)
    existing = next(p for p in enabled.values() if key(p) == ("bns_2023", "Section 74"))
    expanded = replace(seed, parent_sections=(*seed.parent_sections, existing))
    assert add_trial_links(seed, expanded, enabled).parent_sections == expanded.parent_sections


def test_ambiguous_target_versions_are_not_chosen(enabled):
    seed = anchor_result(enabled, ("bns_2023", "Section 75"))
    target = next(p for p in enabled.values() if key(p) == ("bnss_2023", "Section 173"))
    other = {**target, "section_id": "another-version", "source": {**target["source"], "sha256": "f" * 64}}
    result = add_trial_links(seed, seed, {**enabled, "another-version": other})
    assert result.parent_sections == seed.parent_sections
    assert "trial_link_missing_or_ambiguous" in result.warnings


def test_json_roundtrip_is_accepted_but_changed_evidence_is_rejected(enabled):
    seed = anchor_result(enabled, ("bns_2023", "Section 75"))
    database_form = replace(seed, parent_sections=tuple(json.loads(json.dumps(seed.parent_sections))))
    case = {"question": "Public synthetic question", "targets": {"conduct": [["bns_2023", "Section 75"]]}}
    summary = summarize(database_form, case, enabled)
    assert summary["target_groups"] == {"conduct": True}
    changed = replace(database_form, parent_sections=({**database_form.parent_sections[0], "text": "Changed evidence"},))
    with pytest.raises(ValueError, match="pinned enabled records"):
        summarize(changed, case, enabled)
