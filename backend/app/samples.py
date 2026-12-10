"""Read-only public templates. Personal cases reference these immutable video files."""
from pathlib import Path

from .config import settings
from .sample_assets import MANIFEST, valid_file


def find(sample_id: str) -> dict | None:
    return next((sample for sample in MANIFEST["cases"] if sample["id"] == sample_id), None)


def paths(sample: dict) -> list[str]:
    root = settings.samples_dir.resolve()
    result = []
    for clip in sample["clips"]:
        path = (root / clip["path"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Sample path is outside the asset directory")
        result.append(str(path))
    return result


def unavailable_reason(sample: dict, *, enforce_limit: bool = True) -> str | None:
    try:
        files = paths(sample)
    except ValueError:
        return "Sample assets are unavailable."
    if not all(valid_file(Path(path), clip) for path, clip in zip(files, sample["clips"])):
        return "Sample video files are missing or damaged. Ask the presenter to prepare the sample library."
    if enforce_limit and len(files) > settings.max_views:
        return f"This case has {len(files)} views; the server currently allows {settings.max_views}."
    return None


def catalog() -> dict:
    entries = []
    for sample in MANIFEST["cases"]:
        reason = unavailable_reason(sample)
        entries.append({"id": sample["id"], "title": sample["title"], "description": sample["description"],
                        "views": len(sample["clips"]), "available": reason is None, "unavailable_reason": reason})
    return {"samples": entries, "source": MANIFEST["source"], "citation": MANIFEST["citation"]}
