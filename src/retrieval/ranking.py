"""Deterministic ranking rules for evidence retrieval — engagement-boosted."""
from __future__ import annotations

import math
from src.state.schemas import RawMessage


def _engagement_score(candidate: dict) -> float:
    """Score based on user's past engagement with this message: opens, replies, recency."""
    events = candidate.get("events") or []
    if not events:
        return 0.0
    opens = sum(1 for e in events if e.get("event_type") in {"open", "opened"})
    replies = sum(1 for e in events if e.get("event_type") in {"reply", "replied"})
    dismissals = sum(1 for e in events if e.get("event_type") in {"dismiss", "dismissed", "muted"})
    # Replies are stronger positive signal than opens; dismissals are negative
    raw = min(1.0, opens * 0.15 + replies * 0.35 - dismissals * 0.20)
    return max(0.0, raw)


def _recency_score(candidate: dict) -> float:
    """More recent messages rank higher. ISO date string comparison is sufficient."""
    created_at = candidate.get("created_at", "")
    if not created_at:
        return 0.0
    # Normalize: 2026-xx dates score ~0.8+, older dates decay
    try:
        year = int(created_at[:4])
        # Simple linear decay: 2026 → 1.0, 2025 → 0.5, earlier → lower
        return max(0.0, min(1.0, 0.5 + (year - 2025) * 0.5))
    except (ValueError, IndexError):
        return 0.0


def _primary_match_tier(message: RawMessage, candidate: dict) -> int:
    """0=sender, 1=group, 2=business, 3=conv_type, 4=no_match."""
    if message.sender_user_id and message.sender_user_id == candidate.get("sender_user_id"):
        return 0
    if message.group_id and message.group_id == candidate.get("group_id"):
        return 1
    if message.business_id and message.business_id == candidate.get("business_id"):
        return 2
    if message.conversation_type.value == candidate.get("conversation_type"):
        return 3
    return 4


def engagement_rank_score(message: RawMessage, candidate: dict) -> float:
    """Composite score: lower primary tier + engagement + recency.

    Returns a float where higher is better (we sort descending).
    Tier contributes the dominant component; engagement and recency break ties.
    """
    tier = _primary_match_tier(message, candidate)
    if tier == 4:
        return -1.0  # disqualified
    # Map tier 0→1.0, 1→0.75, 2→0.50, 3→0.25
    tier_score = 1.0 - tier * 0.25
    engagement = _engagement_score(candidate)
    recency = _recency_score(candidate)
    return tier_score + 0.15 * engagement + 0.10 * recency


def deterministic_match_rank(message: RawMessage, candidate: dict[str, str]) -> tuple[int, str]:
    """Kept for backward-compatibility with tests."""
    tier = _primary_match_tier(message, candidate)
    return (tier, candidate.get("created_at", ""))


def deterministic_candidates(message: RawMessage, history: list[dict]) -> list[dict]:
    """Return candidates ranked by tier + engagement + recency (best first)."""
    scored = [
        (engagement_rank_score(message, row), row)
        for row in history
        if _primary_match_tier(message, row) < 4 and row.get("message_id") != message.message_id
    ]
    return [row for _, row in sorted(scored, key=lambda x: x[0], reverse=True)]
