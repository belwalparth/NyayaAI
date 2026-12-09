"""Bounded provision dependencies, independent of question wording or life section.

These links help evidence assembly; they do not certify complete/current law.
Only enabled, checksum-matching source records may supply a dependency.
"""

from dataclasses import dataclass, replace

from backend.retrieval.search import SearchResult


@dataclass(frozen=True)
class ContextRule:
    document: str
    triggers: tuple[str, ...]  # Empty means any retrieved provision in this document.
    supporting: tuple[str, ...]


RULES = (
    ContextRule("model_tenancy_2021", (), ("Model clause 1 (State/UT adoption required)",
                                         "Model clause 2 (State/UT adoption required)",
                                         "Model clause 3 (State/UT adoption required)")),
    ContextRule("model_tenancy_2021", ("Model clause 15 (State/UT adoption required)",),
                ("Model Second Schedule - repair responsibilities (State/UT adoption required)",)),
    ContextRule("consumer_ecommerce_2020", (), ("2020 E-Commerce Rule 2 - scope and exceptions",)),
    ContextRule("domestic_violence_2005", (), ("Section 3", "Section 5", "Section 12")),
    ContextRule("posh_2013", (), ("Section 2", "Section 9")),
    ContextRule("pocso_2012", (), ("Section 2", "Section 19", "Section 24")),
    ContextRule("bns_2023", ("Section 85",), ("Section 86",)),
    ContextRule("transfer_property_1882", (), ("Section 105", "Section 106", "Section 117")),
    ContextRule("registration_1908", ("Section 17", "Section 49"), ("Section 17", "Section 49")),
    ContextRule("it_2000", ("Section 43", "Section 66"), ("Section 43", "Section 66")),
    ContextRule("bnss_2023", ("Section 179", "Section 180", "Section 181", "Section 182"),
                ("Section 179", "Section 180", "Section 181", "Section 182")),
    ContextRule("legal_services_1987", ("Section 12", "Section 13"), ("Section 12", "Section 13")),
    ContextRule("bsa_2023", ("Section 61", "Section 62", "Section 63"),
                ("Section 61", "Section 62", "Section 63")),
)
MAX_ADDED_PARENTS = 6
MAX_ADDED_CHARACTERS = 12_000


def add_supporting_context(result: SearchResult, available: tuple[dict, ...]) -> SearchResult:
    by_label = {(p["source"]["document_id"], p["source"]["sha256"], p.get("provision_label")): p
                for p in available}
    parents = {p["section_id"]: p for p in result.parent_sections}
    warnings = set(result.warnings)
    # Breadth first: one dependency per retrieved parent before its next one.
    # No recursive expansion; the budget never truncates a legal provision.
    pending = []
    for parent in result.parent_sections:
        source = parent["source"]
        labels = [label for rule in RULES if rule.document == source["document_id"]
                  and (not rule.triggers or parent.get("provision_label") in rule.triggers)
                  for label in rule.supporting]
        pending.append([(source["document_id"], source["sha256"], label) for label in labels])
    count = characters = 0
    for index in range(max(map(len, pending), default=0)):
        for links in pending:
            if index >= len(links):
                continue
            target = by_label.get(links[index])
            if target is None:
                warnings.add("linked_awareness_context_missing")
            elif target["section_id"] not in parents:
                size = len(target["text"])
                if count >= MAX_ADDED_PARENTS or characters + size > MAX_ADDED_CHARACTERS:
                    warnings.add("supporting_context_budget_reached")
                    continue
                parents[target["section_id"]] = target
                count += 1
                characters += size
    if count:
        warnings.add("linked_awareness_context_added")
    return replace(result, parent_sections=tuple(parents.values()), warnings=tuple(sorted(warnings)))
