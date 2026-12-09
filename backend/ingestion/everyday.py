"""One pinned local-only batch, using the existing PDF and web corpus records."""

from pathlib import Path

from backend.ingestion.awareness import load_awareness_corpora
from backend.ingestion.web_guidance import load_web_guidance
from backend.retrieval.corpus import Corpus

PDF_MANIFEST = Path("data/raw/everyday/pdf.manifest.json")

# Navigation preferences only: Automatic still searches all enabled sources once.
TOPICS = {
    "model_tenancy_2021": ("rental",),
    "consumer_ecommerce_2020": ("consumer",),
    "consumer_ecommerce_2021": ("consumer",),
    "consumer_ecommerce_corrigendum": ("consumer",),
    "cyber_financial_fraud": ("cyber_digital", "consumer"),
    "cyber_matrimonial_fraud": ("cyber_digital", "women_safety"),
    "cyber_social_media": ("cyber_digital",),
    "tenancy_scope": ("rental",),
    "nch_consumer_faq": ("consumer",),
    "nch_help": ("consumer",),
    "motor_digital_guidance": ("motor_traffic",),
    "cyber_reporting_guidance": ("cyber_digital",),
    "women_support_guidance": ("women_safety", "criminal"),
    "women_workplace_guidance": ("women_safety",),
    "nalsa_legal_aid": ("criminal", "women_safety"),
    "police_emergency_guidance": ("criminal", "women_safety"),
}


def load_everyday_corpora() -> tuple[Corpus, ...]:
    return (*load_awareness_corpora(PDF_MANIFEST, for_indexing=True), *load_web_guidance())
