"""Frozen MessageState ownership boundary."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional
from .schemas import RawMessage, ContextPackage


@dataclass
class MessageState:
    raw: RawMessage
    context: Optional[ContextPackage] = None
    content_media: Optional[Any] = None
    trust_context: Optional[Any] = None
    user_preference: Optional[Any] = None
    aggregated: Optional[Any] = None
    reasoning: Optional[Any] = None
    evaluation: Optional[Any] = None
    output: Optional[Any] = None
    execution_trace: dict[str, Any] = field(default_factory=lambda: {
        "cache_hit": False,
        "tier1_cache_hit": False,
        "tier2_cache_hits": [],
        "workers_executed": [],
        "workers_skipped": [],
        "fallbacks_triggered": [],
        "errors_recovered": [],
    })

    @classmethod
    def root_sections(cls) -> tuple[str, ...]:
        return ("raw", "context", "content_media", "trust_context", "user_preference",
                "aggregated", "reasoning", "evaluation", "output", "execution_trace")
