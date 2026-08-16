"""Dependency-free lexical similarity for Stage 2 retrieval."""
from __future__ import annotations
import re

TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


def tokens(text: str) -> set[str]:
    return set(TOKEN_RE.findall((text or "").lower()))


def jaccard_similarity(left: str, right: str) -> float:
    left_tokens, right_tokens = tokens(left), tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
