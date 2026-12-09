"""Synthetic retrieval smoke checks across life areas; not a legal-accuracy benchmark."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from backend.retrieval.collections import local_preview_enabled, reviewed_collections, search_collections, select_collections
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.generation.answers import make_evidence
from backend.generation.openai_provider import OpenAISettings, prepare_openai_request


# Public synthetic fixtures, never collected real-user conversations.
CASES = (
    ("deposit_scope", "auto", "For renting a residential flat, is a deposit equal to two months of rent a universal legal requirement in India?", "model_tenancy_2021", "Model clause 11 "),
    ("deposit_details", "rental", "My landlord wants a security deposit before I rent a house. What determines the allowed amount?", "model_tenancy_2021", "Model clause 11 "),
    ("rental_repairs", "rental", "Who pays for repairs in a rented flat?", "model_tenancy_2021", "Model clause 15 "),
    ("rental_entry", "rental", "Can a landlord enter a tenant's room without telling them?", "model_tenancy_2021", "Model clause 17 "),
    ("online_returns", "consumer", "An online seller delivered defective goods and refuses a return. What can a consumer do?", "consumer_ecommerce_2020", "2020 E-Commerce Rule 6"),
    ("consumer_grievance", "consumer", "Where can a customer register and track a complaint about a seller?", "nch_help", "NCH grievance FAQ"),
    ("bank_otp", "cyber_digital", "Someone claiming to be a bank employee asks for an OTP and card PIN. What should a customer do?", "cyber_financial_fraud", ""),
    ("cyber_reporting", "cyber_digital", "A person lost money in an online scam. Where can financial cyber fraud be reported?", "cyber_reporting_guidance", ""),
    ("social_impersonation", "cyber_digital", "A fake social media account was created using a person's identity. What should they do?", "cyber_social_media", ""),
    ("workplace_online", "women_safety", "Can a woman report workplace sexual harassment online using SHe-Box?", "women_workplace_guidance", "SHe-Box"),
    ("violence_support", "women_safety", "Where can a woman get temporary shelter and legal help after violence at home?", "women_support_guidance", "One Stop Centre"),
    ("legal_aid_application", "criminal", "How can a person apply for free legal aid if they cannot fill in a form?", "nalsa_legal_aid", "Applying"),
    ("digital_licence", "motor_traffic", "Can a driver show a driving licence in DigiLocker instead of a physical card?", "motor_digital_guidance", ""),
    ("emergency_help", "criminal", "Which number should a person call for police help during an emergency?", "police_emergency_guidance", ""),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or not local_preview_enabled():
        parser.error("Choose a new report path and enable the local-only corpus preview.")
    collections = reviewed_collections()
    corpora = {c.corpus_id: c for group in collections for c in group.corpora}
    spec = EmbeddingSpec()
    embedder = OpenAIEmbedder(os.environ.get("OPENAI_API_KEY", ""))
    report = {"recorded_at_utc": datetime.now(timezone.utc).isoformat(),
              "active_snapshots": len(corpora), "active_chunks": sum(len(c.chunks) for c in corpora.values()),
              "query_embedding_requests": 0, "query_embedding_tokens": 0, "generation_requests": 0,
              "cases": [], "limitations": ["Annotated candidate inclusion is not legal accuracy or applicability.",
                                             "No real-user conversation stored; these are public synthetic fixtures."]}
    try:
        with connect_database(os.environ.get("DATABASE_URL", "")) as connection:
            register_types(connection)
            for name, topic, question, document, prefix in CASES:
                selected = select_collections(topic, collections)
                result = search_collections(question, connection, collections, spec, embedder,
                                            preferred=selected if topic != "auto" else ())
                report["query_embedding_requests"] += 1
                report["query_embedding_tokens"] += token_counts([question], spec)[0]
                records = [{"document_id": p["source"]["document_id"], "provision": p.get("provision_label") or str(p["section_number"])} for p in result.parent_sections]
                included = any(p["document_id"] == document and p["provision"].startswith(prefix) for p in records)
                try:
                    prepare_openai_request(question, make_evidence(result), OpenAISettings())
                    size_check = True
                except ValueError:
                    size_check = False
                row = {"id": name, "topic": topic, "expected_document": document,
                       "expected_provision_prefix": prefix, "candidate_included": included,
                       "generation_input_fits": size_check, "retrieved_evidence": records,
                       "warnings": list(result.warnings)}
                report["cases"].append(row)
                print(json.dumps({"case": name, "candidate_included": included, "generation_input_fits": size_check}), flush=True)
    finally:
        embedder.client.close()
        report["candidate_targets_included"] = sum(r["candidate_included"] for r in report["cases"])
        with args.output.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")


if __name__ == "__main__":
    main()
