"""Saved file -> problem matches in ~/.config/dsa-notes/state.json."""

from __future__ import annotations

import json
from pathlib import Path


def load_state(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"matches": {}}
    if not isinstance(data, dict):
        return {"matches": {}}
    matches = data.get("matches")
    if not isinstance(matches, dict):
        data["matches"] = {}
    return data


def get_match(path: Path, filename: str) -> str | None:
    slug = load_state(path).get("matches", {}).get(filename)
    return str(slug) if slug else None


def save_match(path: Path, filename: str, slug: str) -> None:
    data = load_state(path)
    data.setdefault("matches", {})[filename] = slug
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)
