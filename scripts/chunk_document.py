"""Reconstruct sections and conservative structural chunks from extracted pages."""

import argparse
from pathlib import Path

from backend.ingestion.chunking import ChunkingError, build_chunks, load_pages, write_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=Path,
                        default=Path("data/processed/consumer_protection_2019.pages.jsonl"))
    parser.add_argument("--sections", type=Path,
                        default=Path("data/processed/consumer_protection_2019.sections.jsonl"))
    parser.add_argument("--chunks", type=Path,
                        default=Path("data/processed/consumer_protection_2019.chunks.jsonl"))
    # This CLI defaults to the inspected Act artifact, not arbitrary legal PDFs.
    parser.add_argument("--expected-pages", type=int, default=40)
    parser.add_argument("--expected-sections", type=int, default=107)
    parser.add_argument("--soft-limit", type=int, default=6000)
    args = parser.parse_args()
    if len({path.resolve() for path in (args.pages, args.sections, args.chunks)}) != 3:
        parser.error("Input and both output paths must be distinct.")
    try:
        pages, checksum = load_pages(args.pages)
        sections, chunks = build_chunks(
            pages, checksum, expected_pages=args.expected_pages,
            expected_sections=args.expected_sections, soft_limit=args.soft_limit,
        )
        write_jsonl(sections, args.sections)
        write_jsonl(chunks, args.chunks)
    except (ChunkingError, OSError) as exc:
        parser.exit(1, f"Chunking failed: {exc}\n")
    print(f"Wrote {sum(s.section_number is not None for s in sections)} sections, "
          f"{sum(s.section_number is None for s in sections)} front-matter records, "
          f"and {len(chunks)} chunks")
    print(f"Sections with structural splits: {sorted({c.section_number for c in chunks if c.requires_parent_context})}")
    print(f"Oversized chunk sections: {sorted({c.section_number for c in chunks if 'oversized_chunk' in c.warnings})}")
    print(f"Ambiguous structural boundaries: {[s.section_number for s in sections if 'ambiguous_structural_boundaries' in s.warnings]}")
    print("All source characters retained, including layout artifacts; human review required.")


if __name__ == "__main__":
    main()
