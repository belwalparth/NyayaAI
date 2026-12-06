"""Bounded local experiment, not a production query planner or legal benchmark."""

import argparse
from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter

from backend.generation.answers import GenerationError, make_evidence
from backend.generation.openai_provider import OpenAIGenerator, OpenAISettings, prepare_openai_request
from backend.retrieval.collections import expand_collection_context, local_preview_enabled, reviewed_collections
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.search import SearchResult, require_ready, search_exact
from backend.retrieval.supporting_context import MAX_ADDED_CHARACTERS, MAX_ADDED_PARENTS


FIXTURES = Path("data/evaluation/retrieval_strategies.json")
REPORT = Path("data/reports/retrieval_strategies.comparison.json")
# Experiment only: BNSS 173 explicitly references BNS 74/75; lease registration
# is checked alongside Registration Act requirements. These are not new chat rules.
LINKS = {
    ("bns_2023", "Section 74"): (("bnss_2023", "Section 173"),),
    ("bns_2023", "Section 75"): (("bnss_2023", "Section 173"),),
    ("transfer_property_1882", "Section 107"): (("registration_1908", "Section 17"), ("registration_1908", "Section 49")),
}


def label(parent):
    return parent.get("provision_label") or f"Section {parent['section_number']}"


def key(parent):
    return parent["source"]["document_id"], label(parent)


def select_needs(results, limit=5):
    """Round robin by need priority; preserve original similarities and full parents."""
    if not results or any(r.corpus_ids != results[0].corpus_ids for r in results):
        raise ValueError("Need searches must share exactly the same enabled scope")
    matches, seen = [], set()
    for rank in range(max(len(r.matches) for r in results)):
        for result in results:
            if rank >= len(result.matches):
                continue
            match = result.matches[rank]
            identity = match.corpus_id, match.chunk["chunk_id"]
            if identity not in seen and len(matches) < limit:
                matches.append(match)
                seen.add(identity)
    parents = {p["section_id"]: p for r in results for p in r.parent_sections}
    wanted = dict.fromkeys(m.chunk["parent_section_id"] for m in matches)
    return replace(results[0], matches=tuple(matches), parent_sections=tuple(parents[i] for i in wanted))


def add_trial_links(seed, expanded, available):
    """Use pinned enabled targets, sharing the existing additional-context budget."""
    parents = {p["section_id"]: p for p in expanded.parent_sections}
    seed_ids = {p["section_id"] for p in seed.parent_sections}
    added = [p for i, p in parents.items() if i not in seed_ids]
    count, characters = len(added), sum(len(p["text"]) for p in added)
    warnings = set(expanded.warnings)
    for anchor in seed.parent_sections:
        for target_key in LINKS.get(key(anchor), ()):
            candidates = [p for p in available.values() if key(p) == target_key]
            # An ambiguous version is a gap, not an arbitrary choice.
            if len(candidates) != 1:
                warnings.add("trial_link_missing_or_ambiguous")
                continue
            target = candidates[0]
            if target["section_id"] in parents:
                continue
            if count >= MAX_ADDED_PARENTS or characters + len(target["text"]) > MAX_ADDED_CHARACTERS:
                warnings.add("trial_link_budget_reached")
                continue
            parents[target["section_id"]] = target
            count += 1
            characters += len(target["text"])
    return replace(expanded, parent_sections=tuple(parents.values()), warnings=tuple(sorted(warnings)))


def summarize(result, case, available):
    # PostgreSQL JSON arrays are lists; pinned dataclasses also contain tuples.
    # Compare their canonical JSON, as the production evidence validator does.
    if any(json.dumps(available.get(p["section_id"]), sort_keys=True) != json.dumps(p, sort_keys=True)
           for p in result.parent_sections):
        raise ValueError("Evidence differs from pinned enabled records")
    present = {key(p) for p in result.parent_sections}
    targets = {tuple(p) for group in case["targets"].values() for p in group}
    try:
        prepare_openai_request(case["question"], make_evidence(result), OpenAISettings())
        fits = True
    except GenerationError:
        fits = False
    return {
        "target_groups": {need: any(tuple(p) in present for p in alternatives)
                          for need, alternatives in case["targets"].items()},
        "parent_count": len(result.parent_sections),
        "parents_outside_annotated_targets": sum(key(p) not in targets for p in result.parent_sections),
        "full_request_fits": fits,
        "matches": [{"document": m.chunk["source"]["document_id"], "provision": label(m.chunk),
                     "cosine_similarity": m.similarity} for m in result.matches],
        "evidence": [{"section_id": p["section_id"], "document": key(p)[0], "provision": key(p)[1]}
                     for p in result.parent_sections],
        "warnings": list(result.warnings),
    }


def save(report):
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def generate_case(report, cases, case_id, corpora, available):
    case = next(c for c in cases if c["id"] == case_id)
    row = next(c for c in report["cases"] if c["id"] == case_id)
    generator = OpenAIGenerator(OpenAISettings(timeout_seconds=45), os.environ["OPENAI_API_KEY"])
    try:
        for mode, details in row["modes"].items():
            if not details["full_request_fits"] or "generation" in details:
                continue
            result = SearchResult(tuple(corpora), "openai", report["embedding_model"], (),
                                  tuple(available[p["section_id"]] for p in details["evidence"]),
                                  tuple(details["warnings"]))
            started = perf_counter()
            report["generation_requests_attempted"] += 1
            try:
                response = generator.generate(case["question"], make_evidence(result))
                details["generation"] = {"answer": response["answer"], "validation": response["validation"],
                                         "sources": [{"id": s["id"], "document": s["source"]["document_id"],
                                                      "provision": label(s)} for s in response["sources"]],
                                         "usage": response["usage"]}
            except GenerationError as exc:
                details["generation"] = {"error_type": type(exc).__name__}
            details["generation"]["seconds"] = round(perf_counter() - started, 3)
            save(report)
            print(f"Generation checked: {case_id}/{mode}", flush=True)
    finally:
        generator.client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true")
    parser.add_argument("--reuse-report", action="store_true", help="Reconstruct pinned evidence without new query embeddings")
    parser.add_argument("--generate-case", choices=["park_woman"], help="Six illustrative answer attempts, one per arm")
    args = parser.parse_args()
    if not local_preview_enabled():
        parser.error("Requires explicitly enabled local-only corpus")
    fixture_hash = sha256(FIXTURES.read_bytes()).hexdigest()
    cases = json.loads(FIXTURES.read_text(encoding="utf-8"))["cases"]
    collections = reviewed_collections()
    corpora = {c.corpus_id: c for g in collections for c in g.corpora}
    available = {p.section_id: asdict(p) for c in corpora.values() for p in c.sections}
    present = {key(p) for p in available.values()}
    if any(tuple(target) not in present for c in cases for group in c["targets"].values() for target in group):
        raise ValueError("Every annotated target must exist in the pinned enabled corpus")
    spec = EmbeddingSpec(model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"))
    if args.reuse_report:
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        if (report["fixtures_sha256"] != fixture_hash or report["corpus_ids"] != list(corpora)
                or report["embedding_model"] != spec.model):
            raise ValueError("Saved report does not match current fixtures, scope or model")
    else:
        texts = list(dict.fromkeys(q for c in cases for q in (c["question"], c["rewrite"], *c["queries"])))
        report = {"manual_queries": True, "fixtures_sha256": fixture_hash, "corpus_ids": list(corpora),
                  "embedding_model": spec.model, "query_embedding_requests": 0,
                  "query_embedding_tokens": sum(token_counts(texts, spec)),
                  "source_embedding_requests": 0, "generation_requests_attempted": 0, "cases": [],
                  "limits": ["Handwritten plans do not measure an automated planner's fact preservation or latency.",
                             "Annotated target inclusion is not legal accuracy, privacy coverage or answer completeness.",
                             "Parents outside targets may be relevant qualifications; the count is not an irrelevance score.",
                             "Illustrative answer generations are single samples, not a stable model-quality estimate.",
                             "All arms retain existing context rules; links arms add experimental cross-source links only.",
                             "No production retrieval, corpus or hosted settings changed."]}
        embedder = OpenAIEmbedder(os.environ["OPENAI_API_KEY"])
        try:
            with connect_database(os.environ["DATABASE_URL"]) as connection:
                register_types(connection)
                require_ready(connection, list(corpora), spec)
                vectors, embedding_seconds = {}, {}
                for index, text in enumerate(texts, 1):
                    started = perf_counter()
                    vectors[text] = embedder.embed([text], spec)[0]
                    embedding_seconds[text] = perf_counter() - started
                    report["query_embedding_requests"] += 1
                    print(f"Embedded synthetic query {index}/{len(texts)}", flush=True)
                for case in cases:
                    results, search_seconds = {}, {}
                    for q in dict.fromkeys((case["question"], case["rewrite"], *case["queries"])):
                        started = perf_counter()
                        results[q] = search_exact(connection, list(corpora), spec, vectors[q], top_k=20)
                        search_seconds[q] = perf_counter() - started
                    seeds = {"baseline": select_needs([results[case["question"]]]),
                             "rewrite": select_needs([results[case["rewrite"]]]),
                             "decompose": select_needs([results[q] for q in case["queries"]])}
                    row = {"id": case["id"], "modes": {},
                           "decomposition_need_candidates": [[key(p) for p in results[q].parent_sections[:5]] for q in case["queries"]]}
                    for name, seed in seeds.items():
                        expanded = expand_collection_context(seed, collections)
                        for suffix, result in (("", expanded), ("_links", add_trial_links(seed, expanded, available))):
                            details = summarize(result, case, available)
                            details["embedding_inputs_per_question"] = len(set(case["queries"])) if name == "decompose" else 1
                            queries = case["queries"] if name == "decompose" else [case["question"] if name == "baseline" else case["rewrite"]]
                            details["sampled_embedding_seconds"] = round(sum(embedding_seconds[q] for q in set(queries)), 3)
                            details["sampled_search_seconds"] = round(sum(search_seconds[q] for q in set(queries)), 3)
                            row["modes"][name + suffix] = details
                    report["cases"].append(row)
                    save(report)
                    print(json.dumps({"id": case["id"], "coverage": {m: r["target_groups"] for m, r in row["modes"].items()}}), flush=True)
        finally:
            embedder.client.close()
    if args.generate_case:
        generate_case(report, cases, args.generate_case, corpora, available)


if __name__ == "__main__":
    main()
