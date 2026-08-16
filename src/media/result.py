"""Shared structured result contract for recoverable media processing."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from typing import Any

@dataclass(frozen=True)
class MediaAnalysis:
    text: str | None
    confidence: float | None
    status: str
    trace_code: str | None = None
    cache_hit: bool = False

    def to_cache(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_cache(cls, value: dict[str, Any]) -> "MediaAnalysis":
        return cls(**{key: item for key, item in value.items() if key != "cache_hit"}, cache_hit=True)

