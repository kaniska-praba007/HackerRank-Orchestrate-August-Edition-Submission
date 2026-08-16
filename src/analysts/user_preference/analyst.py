"""Behavioral evidence only; no trust or safety scoring."""
from __future__ import annotations
from src.state.schemas import ContextPackage, RawMessage, UserPreferenceEvidence


def _mean(rows: list[dict], field: str) -> float:
    if not rows: return 0.0
    return sum(float(row.get(field, 0) or 0) for row in rows) / len(rows)


class UserPreferenceAnalyst:
    def analyze(self, message: RawMessage, context: ContextPackage) -> UserPreferenceEvidence:
        evidence = context.history.get("evidence", [])
        events = [event for item in evidence for event in item.get("events", [])]
        opened, replied, dismissed = _mean(events, "message_opened"), _mean(events, "message_replied"), _mean(events, "notification_dismissed")
        interaction = max(0.0, min(1.0, 0.55 * opened + 0.30 * replied - 0.35 * dismissed + 0.25))
        text = message.message_text.lower()
        promotion = interaction if any(term in text for term in ("sale", "offer", "discount")) else 0.5
        event = interaction if any(term in text for term in ("meeting", "event", "register")) else 0.5
        business = interaction if message.business_id else 0.5
        ids = list(context.history.get("evidence_message_ids", []))
        summary = "No relevant historical interaction found." if not events else f"Historical evidence shows {opened:.0%} opens, {replied:.0%} replies, and {dismissed:.0%} dismissals."
        return UserPreferenceEvidence(interaction, opened, dismissed, promotion, event, business, ids, summary, 0.25 if not events else 0.65)
