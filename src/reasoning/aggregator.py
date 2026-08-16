"""Normalizes independent analyst evidence into the reasoner's sole input."""
from __future__ import annotations
from src.state.schemas import AggregatedSignals, ContentMediaEvidence, TrustContextEvidence, UserPreferenceEvidence


def _bounded(value: float) -> float:
    return max(0.0, min(1.0, value))


class EvidenceAggregator:
    def aggregate(self, content: ContentMediaEvidence, trust: TrustContextEvidence, preference: UserPreferenceEvidence) -> AggregatedSignals:
        trust_values = [trust.sender_trust_score, trust.relationship_strength]
        if trust.business_trust_score is not None:
            trust_values.append(trust.business_trust_score)
        risk = max(trust.spam_score, trust.scam_score, trust.phishing_score, trust.impersonation_score)
        evidence_ids = list(dict.fromkeys(preference.historical_evidence_ids))
        conflicts: list[str] = []
        if content.urgency_score >= 0.65 and risk >= 0.50: conflicts.append("high urgency vs high safety risk")
        if preference.interest_score >= 0.65 and trust.interruption_cost >= 0.65: conflicts.append("high relevance vs high interruption cost")
        return AggregatedSignals(
            urgency_score=_bounded(content.urgency_score), trust_score=_bounded(sum(trust_values) / len(trust_values)),
            risk_score=_bounded(risk), relevance_score=_bounded(0.55 * preference.interest_score + 0.25 * preference.engagement_probability + 0.20 * (1 - preference.dismissal_probability)),
            notification_cost=_bounded(trust.interruption_cost), historical_support_score=_bounded(preference.preference_confidence),
            evidence_message_ids=evidence_ids, conflicting_signals=conflicts)
