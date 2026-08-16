"""Tier-1 full-prediction replay cache — skips the entire pipeline on cache hit."""
from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.cache import DiskCache
    from src.state.schemas import RawMessage

_NAMESPACE = "tier1:prediction"
_CACHE_SCHEMA_VERSION = "1"


def _message_hash(message: "RawMessage", cache_version: str) -> str:
    """Deterministic hash over stable message fields. Excludes timestamps."""
    payload = {
        "message_id": message.message_id,
        "user_id": message.user_id,
        "message_text": message.message_text,
        "media_type": message.media_type.value,
        "media_id": getattr(message, "media_id", None),
        "business_id": message.business_id,
        "group_id": message.group_id,
        "sender_user_id": message.sender_user_id,
        "forwarded_count": message.forwarded_count,
        "schema_version": _CACHE_SCHEMA_VERSION,
        "cache_version": cache_version,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class Tier1Cache:
    """Wraps DiskCache with typed get/set for FinalPrediction replay.

    On a cache hit the orchestrator can return the stored prediction
    immediately, bypassing analysts, aggregation, reasoning, and evaluation.
    """

    def __init__(self, cache: "DiskCache") -> None:
        self._cache = cache

    def get(self, message: "RawMessage") -> dict[str, Any] | None:
        key = _message_hash(message, self._cache.version)
        return self._cache.get(f"{_NAMESPACE}:{key}")

    def set(self, message: "RawMessage", prediction_dict: dict[str, Any]) -> None:
        key = _message_hash(message, self._cache.version)
        self._cache.set(f"{_NAMESPACE}:{key}", prediction_dict)

    @staticmethod
    def to_dict(action: str, message_type: str, reason: str, confidence: float, evidence_ids: str) -> dict[str, Any]:
        return {
            "action": action,
            "message_type": message_type,
            "reason": reason,
            "confidence": confidence,
            "evidence_message_ids": evidence_ids,
        }
