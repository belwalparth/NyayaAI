"""Integration probes for the development image and Compose data mounts."""

import argparse
import errno
import os
from pathlib import Path
import tempfile


def check_image() -> None:
    """Run with docker run (without Compose mounts or environment injection)."""
    app = Path("/app")
    unexpected = [str(path.relative_to(app)) for path in app.rglob("*")
                  if path.is_file() and (path.name.startswith(".env")
                                         or path.suffix in {".pdf", ".jsonl", ".pem", ".key"})]
    if unexpected:
        raise RuntimeError(f"Unexpected private/data files in image: {unexpected}")
    if set((app / "data").rglob("*")) != {app / "data/raw", app / "data/processed", app / "data/reports"}:
        raise RuntimeError("Image data directories must be empty.")
    if "NYAYAAI_CONTAINER_CHECK" in os.environ:
        raise RuntimeError("Runtime-only marker must not exist in image environment.")
    print("PASS: image has empty data directories and no .env/PDF/JSONL/key files in /app")


def check_mounts(expect_marker: bool) -> None:
    raw = Path("/app/data/raw")
    processed = Path("/app/data/processed")
    try:
        with tempfile.NamedTemporaryFile(dir=raw, prefix=".nyaya-write-probe-"):
            pass
    except OSError as exc:
        if exc.errno != errno.EROFS:
            raise RuntimeError("Raw mount must reject writes as a read-only filesystem.") from exc
    else:
        raise RuntimeError("Raw mount unexpectedly allowed writes.")
    with tempfile.NamedTemporaryFile(dir=processed, prefix=".nyaya-write-probe-", mode="w+") as probe:
        probe.write("processed mount write check")
        probe.flush()
        probe.seek(0)
        if probe.read() != "processed mount write check":
            raise RuntimeError("Processed mount read/write check failed.")
    with tempfile.NamedTemporaryFile(dir=Path("/app/data/reports"), prefix=".nyaya-report-probe-", mode="w+") as probe:
        probe.write("reports mount write check")
        probe.flush()
        probe.seek(0)
        if probe.read() != "reports mount write check":
            raise RuntimeError("Reports mount read/write check failed.")
    if expect_marker and os.environ.get("NYAYAAI_CONTAINER_CHECK") != "runtime-only-check":
        raise RuntimeError("Runtime environment injection check failed.")
    print("PASS: raw rejects writes; processed/reports allow reads/writes; probe files cleaned up")
    if expect_marker:
        print("PASS: runtime environment marker received (no secret values printed)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["image", "mounts"])
    parser.add_argument("--expect-marker", action="store_true")
    args = parser.parse_args()
    if os.getuid() == 0:
        raise RuntimeError("Container must run as a non-root user.")
    if args.mode == "image":
        check_image()
    else:
        check_mounts(args.expect_marker)


if __name__ == "__main__":
    main()
