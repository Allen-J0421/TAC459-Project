"""Reproducible installer for the 14 public VARS interface demo clips; no annotations.

From backend/: python -m app.sample_assets --source /path/to/SoccerNet-MVFoul-Samples
Omit --source to fetch the pinned public files. Never downloads the gated full dataset.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import urllib.request
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

MANIFEST = json.loads((Path(__file__).with_name("sample_manifest.json")).read_text())
SOURCE_BASE = f"https://raw.githubusercontent.com/SoccerNet/sn-mvfoul/{MANIFEST['revision']}/VARS%20interface/dataset/"


@lru_cache(maxsize=128)
def _verified(path: str, modified: int, size: int, digest: str) -> bool:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest


def valid_file(path: Path, clip: dict) -> bool:
    try:
        stat = path.stat()
        return stat.st_size == clip["bytes"] and _verified(str(path), stat.st_mtime_ns, stat.st_size, clip["sha256"])
    except OSError:
        return False


def install(destination: Path, source: Path | None = None) -> tuple[int, int]:
    """Atomic per-file writes; a validated existing installation is a no-op."""
    destination = destination.resolve()
    installed = skipped = 0
    for sample in MANIFEST["cases"]:
        for clip in sample["clips"]:
            target = destination / clip["path"]
            if valid_file(target, clip):
                skipped += 1
                continue
            if source is not None:
                data = (source / clip["path"]).read_bytes()
            else:
                request = urllib.request.Request(SOURCE_BASE + quote(clip["path"]), headers={"User-Agent": "RefAI-demo-assets"})
                with urllib.request.urlopen(request, timeout=45) as response:
                    data = response.read(clip["bytes"] + 1)
            if len(data) != clip["bytes"] or hashlib.sha256(data).hexdigest() != clip["sha256"]:
                raise ValueError(f"Sample checksum failed: {clip['path']}")
            target.parent.mkdir(parents=True, exist_ok=True)
            temp_name = None
            try:
                with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
                    temp_name = temp.name
                    temp.write(data)
                os.replace(temp_name, target)
            finally:
                if temp_name and Path(temp_name).exists():
                    Path(temp_name).unlink()
            installed += 1
    return installed, skipped


if __name__ == "__main__":
    from .config import settings
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Local official interface sample directory (optional)")
    parser.add_argument("--dest", type=Path, default=settings.samples_dir)
    args = parser.parse_args()
    installed, skipped = install(args.dest, args.source)
    print(f"Samples ready at {args.dest}: {installed} installed, {skipped} verified existing clips; 5 templates.")
