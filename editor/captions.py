"""Write caption files for a person LoRA. The face is not described."""

from __future__ import annotations

import json
import re
from pathlib import Path

_SAFE_TRIGGER = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
_FACE_WORDS = re.compile(
    r"\b(face|eyes|eye|nose|lips|mouth|beautiful|pretty|handsome|attractive|hair|freckles)\b",
    re.IGNORECASE,
)


class CaptionError(ValueError):
    """The trigger word or a caption line cannot be saved."""


def clean_note(note: str) -> str:
    """Drop words that describe the face. Keep clothes, place, light, and pose."""
    parts = [part.strip() for part in note.split(",")]
    kept = [part for part in parts if part and _FACE_WORDS.search(part) is None]
    return ", ".join(kept)


def caption_line(trigger: str, note: str) -> str:
    """One training line: trigger first, then only what changes between photos."""
    if _SAFE_TRIGGER.match(trigger) is None:
        raise CaptionError("Use a short trigger word: letters, numbers, underscore.")
    cleaned = clean_note(note)
    if cleaned:
        return f"{trigger}, {cleaned}"
    return trigger


def write_dataset(folder: Path, trigger: str, rows: list[dict[str, str]]) -> Path:
    """Write 0001.txt style captions next to a dataset.json. Images stay where they are."""
    if _SAFE_TRIGGER.match(trigger) is None:
        raise CaptionError("Use a short trigger word: letters, numbers, underscore.")
    if not rows:
        raise CaptionError("Add at least one photo note.")
    root = folder.resolve()
    target = (root / trigger).resolve()
    if not target.is_relative_to(root):
        raise CaptionError("The trigger word cannot leave the dataset folder.")
    target.mkdir(parents=True, exist_ok=True)
    written: list[dict[str, str]] = []
    for index, row in enumerate(rows, start=1):
        line = caption_line(trigger, str(row.get("note", "")))
        name = f"{index:04d}.txt"
        (target / name).write_text(line + "\n", encoding="utf-8")
        written.append({"file": name, "caption": line, "source": str(row.get("source", ""))})
    manifest = {
        "trigger": trigger,
        "dont_caption": "face and identity",
        "base_family": "sd15",
        "flip_ok": False,
        "items": written,
    }
    (target / "dataset.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return target
