"""JSON extraction helpers for structured Gemini responses."""
from __future__ import annotations

import json
import re
from typing import Any


def extract_json_block(text: str) -> str:
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fenced:
        return fenced.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text.strip()


def parse_structured_output(text: str) -> dict[str, Any]:
    payload = extract_json_block(text)
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError("structured output must be a JSON object")
    return value
