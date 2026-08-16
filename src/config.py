"""Configuration loading. YAML files are JSON-compatible YAML to avoid runtime dependencies."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any


def load_config(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8-sig") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"config must be an object: {path}")
    return value

