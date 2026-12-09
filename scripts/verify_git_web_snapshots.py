"""Verify committed/staged snapshot bytes, catching checkout/newline drift before release."""

import argparse
from hashlib import sha256
import json
from pathlib import PurePosixPath
import subprocess


def verify(*, staged: bool = False) -> int:
    def read(path: str) -> bytes:
        return subprocess.check_output(["git", "show", f"{'' if staged else 'HEAD'}:{path}"])

    manifest = json.loads(read("data/raw/everyday/web.manifest.json"))
    for entry in manifest["documents"]:
        path = PurePosixPath("data/raw") / entry["source"]["local_filename"]
        if ".." in path.parts or path.is_absolute() or path.suffix != ".html":
            raise ValueError("Snapshot path escapes the public source directory.")
        if sha256(read(path.as_posix())).hexdigest() != entry["source"]["sha256"]:
            raise ValueError(f"Git snapshot checksum mismatch: {path}. Restore approved bytes; do not repin silently.")
    return len(manifest["documents"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="Check Git's index before committing.")
    args = parser.parse_args()
    print(f"PASS: {verify(staged=args.staged)} Git web snapshots match their pinned raw-byte checksums.")
