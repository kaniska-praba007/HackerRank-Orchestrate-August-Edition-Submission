"""Loads versioned prompt files from the prompts/ directory."""
from __future__ import annotations

from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2] / "prompts"
_CACHE: dict[str, str] = {}


def load_prompt(name: str, version: str = "v1") -> str:
    """Return the prompt text for the given component name and version."""
    key = f"{name}:{version}"
    if key not in _CACHE:
        path = _ROOT / f"{name}.md"
        if not path.is_file():
            raise FileNotFoundError(f"Prompt file not found: {path}")
        _CACHE[key] = path.read_text(encoding="utf-8")
    return _CACHE[key]
