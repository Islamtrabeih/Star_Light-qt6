"""SHA-256 checksum generator and verifier for all Star-Light project files.

Run as a module to regenerate or verify the manifest:
    python3 -m methods.integrity --generate
    python3 -m methods.integrity --verify
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Callable

MANIFEST_FILENAME = "checksums.json"

REQUIRED_DIRS = [
    "atmosphere",
    "data",
    "methods",
    "orbit",
    "paints",
    "paints/creators",
    "paints/html",
    "paints/menubar",
    "paints/tabs",
    "paints/widgets",
    "solar",
    "ui",
]

# Directories and files excluded from static SHA-256 hashing (runtime/VCS artifacts)
EXCLUDED_DIRS = {".git", "__pycache__", ".venv", "venv", "temp", "images", ".pytest_cache"}
EXCLUDED_FILES = {MANIFEST_FILENAME, "Cash.pickle"}
EXCLUDED_SUFFIXES = (".pyc", ".pyo", ".log")

# User-editable config files checked for existence rather than fixed SHA-256
MUTABLE_FILES = {"ui/conf.ini"}


def compute_sha256(filepath: str | Path, chunk_size: int = 131072) -> str:
    """Compute hex SHA-256 digest of a file using streaming chunks."""
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def collect_project_files(root_dir: str | Path) -> tuple[list[str], list[str]]:
    """Return sorted (static_files, mutable_files) relative POSIX paths under root_dir."""
    root = Path(root_dir).resolve()
    static_files: list[str] = []
    mutable_files: list[str] = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        rel_dir = Path(dirpath).relative_to(root)
        for fname in sorted(filenames):
            if fname in EXCLUDED_FILES or fname.endswith(EXCLUDED_SUFFIXES):
                continue
            rel_posix = (rel_dir / fname).as_posix()
            if rel_posix in MUTABLE_FILES:
                mutable_files.append(rel_posix)
            else:
                static_files.append(rel_posix)

    return static_files, mutable_files


def generate_manifest(root_dir: str | Path = ".", output_path: str | Path | None = None) -> dict:
    """Generate SHA-256 checksums for all project files and write checksums.json."""
    root = Path(root_dir).resolve()
    out_file = Path(output_path) if output_path else (root / MANIFEST_FILENAME)

    static_files, mutable_files = collect_project_files(root)
    hashes = {rel: compute_sha256(root / rel) for rel in static_files}

    manifest = {
        "algorithm": "sha256",
        "required_dirs": REQUIRED_DIRS,
        "mutable_files": mutable_files,
        "file_count": len(hashes),
        "files": hashes,
    }
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=False)
        f.write("\n")
    return manifest


def load_manifest(root_dir: str | Path = ".", manifest_path: str | Path | None = None) -> dict:
    root = Path(root_dir).resolve()
    mpath = Path(manifest_path) if manifest_path else (root / MANIFEST_FILENAME)
    with open(mpath, "r", encoding="utf-8") as f:
        return json.load(f)


def verify_manifest(
    root_dir: str | Path = ".",
    manifest_path: str | Path | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> dict:
    """Verify all directories, mutable files, and SHA-256 hashes in checksums.json."""
    root = Path(root_dir).resolve()
    mpath = Path(manifest_path) if manifest_path else (root / MANIFEST_FILENAME)

    if not mpath.exists():
        return {
            "ok": False,
            "total": 0,
            "verified": 0,
            "missing_dirs": [],
            "missing": [str(mpath.name)],
            "modified": [],
            "errors": [f"Checksum manifest not found: {mpath}"],
        }

    manifest = load_manifest(root, mpath)
    req_dirs: list[str] = manifest.get("required_dirs", REQUIRED_DIRS)
    mutable: list[str] = manifest.get("mutable_files", [])
    files_map: dict[str, str] = manifest.get("files", {})

    missing_dirs = [d for d in req_dirs if not (root / d).is_dir()]
    missing: list[str] = []
    modified: list[str] = []
    errors: list[str] = []

    total = len(mutable) + len(files_map)
    verified = 0
    step = 0

    for rel in mutable:
        step += 1
        if progress_callback:
            progress_callback(step, total, rel)
        if (root / rel).is_file():
            verified += 1
        else:
            missing.append(rel)

    for rel, expected_hash in files_map.items():
        step += 1
        if progress_callback:
            progress_callback(step, total, rel)
        fpath = root / rel
        if not fpath.is_file():
            missing.append(rel)
            continue
        try:
            actual_hash = compute_sha256(fpath)
            if actual_hash == expected_hash:
                verified += 1
            else:
                modified.append(rel)
        except OSError as exc:
            errors.append(f"{rel}: {exc}")

    ok = not (missing_dirs or missing or modified or errors)
    return {
        "ok": ok,
        "total": total,
        "verified": verified,
        "missing_dirs": missing_dirs,
        "missing": missing,
        "modified": modified,
        "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(description="Star-Light SHA-256 project file integrity tool")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--generate", action="store_true", help="Generate checksums.json for all project files")
    group.add_argument("--verify", action="store_true", help="Verify all project files against checksums.json")
    parser.add_argument("--root", default=".", help="Project root directory")
    args = parser.parse_args()

    if args.generate:
        manifest = generate_manifest(args.root)
        print(f"Generated {MANIFEST_FILENAME} with {manifest['file_count']} SHA-256 file checksums.")
        sys.exit(0)

    report = verify_manifest(args.root)
    if report["ok"]:
        print(f"OK: Verified {report['verified']}/{report['total']} files (0 missing, 0 modified).")
        sys.exit(0)
    else:
        print(
            f"FAILED: Verified {report['verified']}/{report['total']} | "
            f"missing_dirs={len(report['missing_dirs'])} missing={len(report['missing'])} "
            f"modified={len(report['modified'])} errors={len(report['errors'])}"
        )
        for label, items in (
            ("Missing dirs", report["missing_dirs"]),
            ("Missing files", report["missing"]),
            ("Modified files", report["modified"]),
            ("Errors", report["errors"]),
        ):
            if items:
                print(f"  {label}:")
                for it in items[:20]:
                    print(f"    - {it}")
        sys.exit(1)


if __name__ == "__main__":
    main()
