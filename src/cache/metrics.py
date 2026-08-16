"""Cache hit/miss counters for Tier-1 and per-component Tier-2 tracking."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any


class CacheMetrics:
    """Thread-safe counters for cache hits and misses at each tier."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[str, int] = {
            "tier1_hits": 0,
            "tier1_misses": 0,
            "ocr_hits": 0,
            "ocr_misses": 0,
            "transcription_hits": 0,
            "transcription_misses": 0,
            "content_analyst_hits": 0,
            "content_analyst_misses": 0,
            "trust_analyst_hits": 0,
            "trust_analyst_misses": 0,
            "reasoner_hits": 0,
            "reasoner_misses": 0,
        }

    def record(self, component: str, hit: bool) -> None:
        suffix = "hits" if hit else "misses"
        key = f"{component}_{suffix}"
        with self._lock:
            if key in self._counts:
                self._counts[key] += 1

    def _rate(self, hits_key: str, misses_key: str) -> float:
        h = self._counts[hits_key]
        m = self._counts[misses_key]
        total = h + m
        return round(h / total, 4) if total > 0 else 0.0

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            counts = dict(self._counts)
        return {
            "tier1_hit_rate": self._rate("tier1_hits", "tier1_misses"),
            "tier2_hit_rate": self._rate(
                "ocr_hits",
                "ocr_misses",  # approximate as OCR is the primary tier2 component
            ),
            **counts,
        }

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")


# Global singleton — imported wherever cache access happens
metrics = CacheMetrics()
