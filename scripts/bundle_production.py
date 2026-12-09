"""Build an exact public evidence allowlist, excluding quarantined/unusable snapshots."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil

from backend.retrieval.collections import PRODUCTION_RELEASE, _local_collections
from backend.retrieval.source_scope import exclusion_reason


def bundle(destination: Path) -> None:
    if destination.exists():
        raise ValueError("Choose a new evidence bundle directory.")
    collections = _local_collections()
    corpora = {c.corpus_id: c for group in collections for c in group.corpora}
    if len(corpora) != 52 or sum(len(c.chunks) for c in corpora.values()) != 471:
        raise ValueError("Unexpected release corpus counts.")
    update_names = {d["source"]["local_filename"] for d in json.loads(
        Path("data/raw/consumer_updates/manifest.json").read_text(encoding="utf-8"))["documents"]}
    files = {Path("data/raw") / ("consumer_updates" if c.sections[0].source.local_filename in update_names else "")
             / c.sections[0].source.local_filename for c in corpora.values()}
    files.update(Path("data/processed") / f"consumer_protection_2019.{suffix}.jsonl" for suffix in ("pages", "sections", "chunks"))
    files.update((Path("data/raw/consumer_protection_2019.source.json"),
                  Path("data/raw/consumer_updates/manifest.json"),
                  Path("data/raw/consumer_updates/corrigendum-2020.transcript.txt"),
                  Path("data/raw/everyday/pdf.manifest.json"), Path("data/raw/everyday/web.manifest.json")))
    manifests = (Path("data/raw/awareness/manifest.json"), Path("data/raw/awareness/rights_police.manifest.json"))
    for path in files:
        if not path.resolve().is_relative_to(Path("data").resolve()) or not path.is_file():
            raise ValueError("Release file escapes its source directory or is missing.")
        target = destination / path.relative_to("data")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    # Filter container-only manifest copies. Original historical manifests stay untouched.
    for path in manifests:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["documents"] = [d for d in data["documents"] if not exclusion_reason(d["source"]["document_id"], d["source"]["sha256"])]
        target = destination / path.relative_to("data")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    hashes = {p.relative_to(destination).as_posix(): sha256(p.read_bytes()).hexdigest()
              for p in sorted(destination.rglob("*")) if p.is_file()}
    (destination / "release.json").write_text(json.dumps({"release": PRODUCTION_RELEASE,
        "corpus_ids": sorted(corpora), "chunks": 471, "files": hashes}, indent=2)+"\n", encoding="utf-8")
    print(f"Prepared public release: {len(corpora)} snapshots, 471 chunks, {len(hashes)} files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    bundle(parser.parse_args().destination)
