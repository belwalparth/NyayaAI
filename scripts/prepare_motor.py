"""Rebuild review-only Motor units: python -m scripts.prepare_motor (no API calls)."""

from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from backend.ingestion.chunking import ChunkingError, load_pages
from backend.ingestion.motor import (
    AMENDMENT_LABELS, BASE_LABELS, VERSION, Boundary, amendment_links, build_motor_units,
)


ROOT = Path("data/processed")
PROFILE = ROOT / "motor_vehicles.boundary-profile.json"
REVIEW = Path("data/reports/motor_vehicles.review.json")
LABELS = {"motor_vehicles_1988_historical": BASE_LABELS,
          "motor_vehicles_amendment_2019": AMENDMENT_LABELS}


def prepare() -> dict:
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    if profile["version"] != VERSION:
        raise ChunkingError("Unsupported Motor boundary profile.")
    if [d["document_id"] for d in profile["documents"]] != list(LABELS):
        raise ChunkingError("Motor profile must contain exactly the two expected documents.")
    outputs = []
    summary = {"version": VERSION, "approved_for_retrieval": False,
               "human_review_accepted": profile["human_review_accepted"],
               "independent_legal_review_complete": False,
               "paid_requests": 0, "documents": [],
               "limitations": ["Not a current consolidation; commencement and later amendments unverified.",
                               "Footnotes, page headers and marginal text remain inside source slices.",
                               "Profiles checked by agent; independent legal/human boundary review outstanding.",
                               "Amendment targets are cross-references, not applied legal changes."]}
    links = ()
    for entry in profile["documents"]:
        name = entry["document_id"]
        if entry["pages_file"] != name + ".pages.jsonl":
            raise ChunkingError("Unexpected Motor page artifact filename.")
        pages, page_hash = load_pages(ROOT / entry["pages_file"])
        if page_hash != entry["pages_sha256"]:
            raise ChunkingError("Motor page artifact checksum changed.")
        source = pages[0].source
        # Bind to actual PDF bytes as well as serialized page records.
        if Path(source.local_filename).name != source.local_filename:
            raise ChunkingError("Motor PDF filename must be a basename.")
        pdf = Path("data/raw") / source.local_filename
        if source.document_id != name or sha256(pdf.read_bytes()).hexdigest() != entry["source_sha256"]:
            raise ChunkingError("Motor PDF identity/checksum changed.")
        units = build_motor_units(
            pages, page_hash, expected_pages=entry["expected_pages"],
            source_sha256=entry["source_sha256"],
            boundaries=tuple(Boundary(**b) for b in entry["boundaries"]),
            expected_labels=LABELS[name], end_page=entry["end_page"], end_offset=entry["end_offset"],
        )
        outputs.append((ROOT / (name + ".units.jsonl"), units))
        summary["documents"].append({
            "document_id": name, "units": len(units),
            "unit_counts": dict(Counter(u.kind for u in units)),
            "sections_touching_sparse_or_warned_pages": [u.provision_label for u in units
                if u.kind == "section" and "source_page_requires_visual_review" in u.warnings],
            "samples": [{"label": u.provision_label, "pages": [s.page_number for s in u.page_spans],
                         "start": u.text[:180], "unit_id": u.unit_id} for u in units
                        if u.provision_label in ("1", "2A", "51", "63", "65", "163A", "185", "217A")],
        })
        if name == "motor_vehicles_amendment_2019":
            links = amendment_links(units)
    summary["amendment_links"] = len(links)
    summary["operation_counts"] = dict(Counter(link.operation for link in links))
    for path, records in outputs:
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for record in records:
                handle.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")
    (ROOT / "motor_vehicles.amendment-links.json").write_text(
        json.dumps([asdict(link) for link in links], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="\n")
    review["provision_parsing"] = summary
    REVIEW.write_text(json.dumps(review, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8", newline="\n")
    return summary


if __name__ == "__main__":
    try:
        result = prepare()
    except (ChunkingError, OSError, ValueError, TypeError, KeyError) as exc:
        raise SystemExit(f"Motor preparation failed: {exc}") from exc
    print(json.dumps({"documents": [{"id": d["document_id"], "counts": d["unit_counts"]}
                                   for d in result["documents"]],
                      "amendment_links": result["amendment_links"], "paid_requests": 0}))
