"""Run with python -m scripts.extract_document from the repository root."""

import argparse
from collections import Counter
from pathlib import Path

from backend.ingestion.extraction import ExtractionError, extract_pages, load_source, write_pages


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, default=Path("data/raw/CP Act 2019_1732700731.pdf"))
    parser.add_argument("--source", type=Path,
                        default=Path("data/raw/consumer_protection_2019.source.json"))
    parser.add_argument("--output", type=Path,
                        default=Path("data/processed/consumer_protection_2019.pages.jsonl"))
    args = parser.parse_args()
    if args.output.resolve() in (args.pdf.resolve(), args.source.resolve()):
        parser.error("Output must not overwrite the source PDF or manifest.")
    try:
        records = extract_pages(args.pdf, load_source(args.source))
        write_pages(records, args.output)
    except (ExtractionError, OSError) as exc:
        parser.exit(1, f"Extraction failed: {exc}\n")
    print(f"Wrote {len(records)} pages to {args.output}")
    print(dict(Counter(record.status for record in records)))
    print(f"Pages with warnings: {[record.page_number for record in records if record.warnings]}")


if __name__ == "__main__":
    main()
