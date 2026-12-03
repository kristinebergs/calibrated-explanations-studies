"""Package the raw candidate records needed to regenerate every published analysis.

Creates ``results/archive/wec-raw-results.tar.gz`` (results/ is not tracked
by Git) and the tracked manifest ``evidence/raw_results_archive.json`` with
the archive SHA-256 and one SHA-256 per member. Verify an archive with
``--verify PATH``.

Included: benchmark units and execution records (381), synthetic units (50)
and their oracle-aligned records (50), and run logs. Excluded: smoke runs,
quarantined units (``invalid/``), derived exports, the CE 0.11.3 records
(``reviewer_0113/``, ``useful_0113/``) and anything else under ``results/``.

    python package_raw_results.py
    python package_raw_results.py --verify results/archive/wec-raw-results.tar.gz

The CE 0.11.3 archive of the earlier run is verified against its own manifest:

    python package_raw_results.py --verify results/archive/ce-0.11.3/wec-raw-results.tar.gz         --manifest evidence/ce-0.11.3/raw_results_archive.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
ARCHIVE = RESULTS / "archive" / "wec-raw-results.tar.gz"
MANIFEST = HERE / "evidence" / "raw_results_archive.json"
INCLUDE = (
    ("reviewer_full/units", "*.pkl"),
    ("reviewer_full/status", "*.json"),
    ("reviewer_full", "generate*.log"),
    ("usefulness/units", "*.pkl"),
    ("usefulness/aligned", "*.pkl"),
    ("usefulness", "*.log"),
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def members() -> list[Path]:
    files = []
    for folder, pattern in INCLUDE:
        files += sorted((RESULTS / folder).glob(pattern))
    if any(p.suffix == ".partial" for p in files):
        raise SystemExit("Interrupted writes present; refusing to package")
    return files


def build() -> None:
    files = members()
    counts = {
        "benchmark_units": sum(1 for p in files if p.parent.name == "units" and "reviewer_full" in p.parts),
        "benchmark_status_records": sum(1 for p in files if p.parent.name == "status"),
        "synthetic_units": sum(1 for p in files if p.parent.name == "units" and "usefulness" in p.parts),
        "synthetic_aligned": sum(1 for p in files if p.parent.name == "aligned"),
    }
    if counts != {"benchmark_units": 381, "benchmark_status_records": 381,
                  "synthetic_units": 50, "synthetic_aligned": 50}:
        raise SystemExit(f"Unexpected archive contents: {counts}")
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    entries = []
    with tarfile.open(ARCHIVE, "w:gz", compresslevel=6) as tar:
        for path in files:
            name = "wec-raw-results/" + path.relative_to(RESULTS).as_posix()
            tar.add(path, arcname=name, recursive=False)
            entries.append({"path": name, "bytes": path.stat().st_size, "sha256": sha256(path)})
    manifest = {
        "archive": ARCHIVE.name,
        "archive_bytes": ARCHIVE.stat().st_size,
        "archive_sha256": sha256(ARCHIVE),
        "uncompressed_bytes": sum(e["bytes"] for e in entries),
        "counts": counts,
        "intended_location": "To be deposited by the authors alongside the cited release (not yet published).",
        "restore": "Extract into this study's results/ folder: tar -xzf wec-raw-results.tar.gz && "
                   "move wec-raw-results/* into results/ (yields results/reviewer_full and results/usefulness).",
        "security": "Contains Python pickles. Load only from a trusted, hash-verified copy.",
        "members": entries,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"{ARCHIVE} {manifest['archive_bytes'] / 1e6:.1f} MB, sha256 {manifest['archive_sha256']}")


def verify(path: Path, manifest_path: Path = MANIFEST) -> None:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if sha256(path) != manifest["archive_sha256"]:
        raise SystemExit("Archive SHA-256 does not match the manifest")
    expected = {e["path"]: e["sha256"] for e in manifest["members"]}
    seen = 0
    with tarfile.open(path, "r:gz") as tar:
        for member in tar:
            if not member.isfile() or member.name not in expected:
                raise SystemExit(f"Unexpected archive member {member.name}")
            digest = hashlib.sha256(tar.extractfile(member).read()).hexdigest()
            if digest != expected[member.name]:
                raise SystemExit(f"Hash mismatch: {member.name}")
            seen += 1
    if seen != len(expected):
        raise SystemExit(f"Archive has {seen} of {len(expected)} members")
    print(f"verified {seen} members and archive hash")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--manifest", type=Path, default=MANIFEST, help="Manifest used by --verify")
    args = parser.parse_args()
    verify(args.verify, args.manifest) if args.verify else build()
    sys.exit(0)
