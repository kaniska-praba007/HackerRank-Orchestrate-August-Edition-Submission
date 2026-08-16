"""Deterministic confidence; LLMs and analysts never own final confidence."""
from __future__ import annotations
from src.state.schemas import AggregatedSignals, ContentMediaEvidence, TrustContextEvidence, UserPreferenceEvidence

class ConfidenceEngine:
    def calculate(self, signals: AggregatedSignals, content: ContentMediaEvidence, trust: TrustContextEvidence, preference: UserPreferenceEvidence, execution_trace: dict | None = None) -> float:
        evidence_quality = (content.content_confidence + trust.trust_confidence + preference.preference_confidence) / 3
        agreement = 1.0 - min(0.5, 0.25 * len(signals.conflicting_signals))
        context_strength = 0.5 * signals.trust_score + 0.25 * signals.historical_support_score + 0.25 * (1 - signals.risk_score)
        trace = execution_trace or {}
        fallback_penalty = min(0.25, 0.05 * (len(trace.get("fallbacks_triggered", [])) + len(trace.get("errors_recovered", []))))
        missing_penalty = 0.12 if not signals.evidence_message_ids else 0.0
        return max(0.0, min(1.0, 0.50 * evidence_quality + 0.30 * context_strength + 0.20 * agreement - fallback_penalty - missing_penalty))
