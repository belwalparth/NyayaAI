"""Offline build-time verification of the curated production evidence bundle."""

from pathlib import Path
from hashlib import sha256

from backend.answering import consumer_collection


def main() -> None:
    original, updates = consumer_collection()
    if sha256(Path("data/raw/CP Act 2019_1732700731.pdf").read_bytes()).hexdigest() != original.sections[0].source.sha256:
        raise RuntimeError("Bundled original Consumer PDF checksum changed.")
    if len(original.chunks) != 110 or len(updates) != 6:
        raise RuntimeError("Production Consumer collection differs from the reviewed bundle.")
    data = Path("data")
    approved = {
        "raw/CP Act 2019_1732700731.pdf", "raw/consumer_protection_2019.source.json",
        "raw/consumer_updates/manifest.json", "raw/consumer_updates/corrigendum-2020.pdf",
        "raw/consumer_updates/corrigendum-2020.transcript.txt",
        "raw/consumer_updates/commencement-2351.pdf", "raw/consumer_updates/commencement-2421.pdf",
        "raw/consumer_updates/jurisdiction-2021.pdf", "raw/consumer_updates/fees-2023.pdf",
        "raw/consumer_updates/appointments-2026.pdf",
        "processed/consumer_protection_2019.pages.jsonl",
        "processed/consumer_protection_2019.sections.jsonl",
        "processed/consumer_protection_2019.chunks.jsonl",
    }
    actual = {p.relative_to(data).as_posix() for p in data.rglob("*") if p.is_file()}
    if actual != approved:
        raise RuntimeError("Production image contains missing or unexpected data files.")
    if any(p.name.startswith(".env") or p.suffix in {".pem", ".key"}
           for p in Path("/app").rglob("*") if p.is_file()):
        raise RuntimeError("Production app directory contains a private configuration/key file.")
    print(f"PASS: 7 Consumer documents load offline; original corpus {original.corpus_id}; no extra data files.")


if __name__ == "__main__":
    main()
