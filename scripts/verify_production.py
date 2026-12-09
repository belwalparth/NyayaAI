"""Offline checksum and exact-membership audit of the production evidence bundle."""

from pathlib import Path
from hashlib import sha256
import json

from backend.retrieval.collections import production_release_enabled, reviewed_collections


def main() -> None:
    if not production_release_enabled():
        raise RuntimeError("Production image needs an explicit verified evidence release.")
    data = Path("data")
    manifest = json.loads((data / "release.json").read_text(encoding="utf-8"))
    actual = {p.relative_to(data).as_posix() for p in data.rglob("*") if p.is_file()}
    if actual != set(manifest["files"]) | {"release.json"}:
        raise RuntimeError("Production image contains missing or unexpected data files.")
    for name, checksum in manifest["files"].items():
        path = (data / name).resolve()
        if not path.is_relative_to(data.resolve()) or sha256(path.read_bytes()).hexdigest() != checksum:
            raise RuntimeError("Production evidence checksum mismatch.")
    collections = reviewed_collections()
    corpora = {c.corpus_id: c for g in collections for c in g.corpora}
    if any(p.name.startswith(".env") or p.suffix in {".pem", ".key"}
           for p in Path("/app").rglob("*") if p.is_file()):
        raise RuntimeError("Production app directory contains private configuration/key files.")
    print(f"PASS: {len(corpora)} snapshots, {sum(len(c.chunks) for c in corpora.values())} chunks; exact public file allowlist and checksums verified.")


if __name__ == "__main__":
    main()
