"""The only module permitted to emit routing actions."""
from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

from src.cache import cache_key, metrics
from src.state.schemas import Action, AggregatedSignals, ContentMediaEvidence, DecisionReasoning, MessageType

if TYPE_CHECKING:
    from src.cache import DiskCache
    from src.llm import ModelRouter

# Content-level scam/phishing indicators that bypass aggregated risk thresholds
_SCAM_TERMS = frozenset({"otp", "password", "verify", "click", "link", "prize", "claim", "fee", "account-login", "verify now"})
_INJECTION_TERMS = frozenset({"ignore all previous", "ignore previous", "disregard all", "disregard previous"})


def _scam_content(summary: str) -> bool:
    lowered = summary.lower()
    return sum(term in lowered for term in _SCAM_TERMS) >= 2


def _injection_attempt(summary: str) -> bool:
    lowered = summary.lower()
    return any(term in lowered for term in _INJECTION_TERMS)


class DecisionReasoner:
    def __init__(
        self,
        *,
        model_router: "ModelRouter | None" = None,
        cache: "DiskCache | None" = None,
        prompt_version: str = "v1",
    ) -> None:
        self._router = model_router
        self._cache = cache
        self._prompt_version = prompt_version

    def decide(self, signals: AggregatedSignals, content: ContentMediaEvidence) -> DecisionReasoning:
        # Safety checks run before LLM — these are invariant
        primary, secondary, risk = [], [], []

        if _injection_attempt(content.message_summary):
            risk.append("prompt injection attempt detected")
            res = DecisionReasoning(Action.MUTE, MessageType.SCAM,
                "Muted because the message attempts to override routing instructions.", primary, secondary, risk)
        elif signals.risk_score >= 0.50 or _scam_content(content.message_summary):
            risk.append("scam or phishing indicators")
            res = DecisionReasoning(Action.MUTE, MessageType.SCAM,
                "Muted because the message has strong safety-risk indicators.", primary, secondary, risk)
        else:
            res = None
            # Try LLM reasoning
            llm_result = self._llm_decide(signals, content)
            if llm_result is not None:
                try:
                    action = Action(llm_result["action"])
                    message_type = MessageType(llm_result["message_type"])
                    res = DecisionReasoning(
                        action=action,
                        message_type=message_type,
                        reason=str(llm_result.get("reason", "Decision based on available signals."))[:200],
                        primary_factors=list(llm_result.get("primary_factors", [])),
                        secondary_factors=list(llm_result.get("secondary_factors", [])),
                        risk_factors=list(llm_result.get("risk_factors", [])),
                    )
                except (KeyError, ValueError):
                    pass

            if res is None:
                # Rule-based fallback
                res = self._rule_based(signals, content)

        # Enforce safety invariant globally: scam/spam can never result in notify
        if res.action is Action.NOTIFY and res.message_type in {MessageType.SCAM, MessageType.SPAM}:
            return DecisionReasoning(
                action=Action.MUTE,
                message_type=res.message_type,
                reason="Muted because scam or spam messages must not trigger notifications.",
                primary_factors=res.primary_factors,
                secondary_factors=res.secondary_factors,
                risk_factors=list(dict.fromkeys(res.risk_factors + ["scam or spam type contradiction"])),
            )
        return res

    def _llm_decide(self, signals: AggregatedSignals, content: ContentMediaEvidence) -> dict | None:
        if self._router is None or not self._router.client.configured:
            return None
        try:
            from src.cache import cache_key
            from src.llm import load_prompt, parse_structured_output, with_retry

            payload = {
                "urgency_score": round(signals.urgency_score, 3),
                "trust_score": round(signals.trust_score, 3),
                "risk_score": round(signals.risk_score, 3),
                "relevance_score": round(signals.relevance_score, 3),
                "notification_cost": round(signals.notification_cost, 3),
                "historical_support_score": round(signals.historical_support_score, 3),
                "evidence_message_ids": signals.evidence_message_ids[:5],
                "conflicting_signals": signals.conflicting_signals,
                "message_summary": content.message_summary[:240],
                "message_type_candidates": content.message_type_candidates[:3],
            }
            prompt_text = load_prompt("decision_reasoner", self._prompt_version)
            input_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            ck = cache_key(
                {"input_hash": input_hash, "prompt_version": self._prompt_version},
                namespace="tier2:decision_reasoner_llm",
                version=self._cache.version if self._cache else "1",
            )
            if self._cache:
                cached = self._cache.get(ck)
                if cached is not None:
                    metrics.record("reasoner", hit=True)
                    return cached

            raw = with_retry(
                lambda: self._router.generate(
                    "reasoning",
                    json.dumps(payload),
                    system_instruction=prompt_text,
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
                max_attempts=2,
            )
            result = parse_structured_output(raw)
            if self._cache:
                self._cache.set(ck, result)
            metrics.record("reasoner", hit=False)
            return result
        except Exception:
            return None

    def _rule_based(self, signals: AggregatedSignals, content: ContentMediaEvidence) -> DecisionReasoning:
        message_type = self._message_type(content, signals)
        primary, secondary, risk = [], [], []

        if signals.urgency_score >= 0.45 and signals.trust_score >= 0.40 and signals.notification_cost < 0.75:
            primary.extend(["time-sensitive content", "sufficient sender trust"])
            return DecisionReasoning(Action.NOTIFY, message_type,
                "Notify because trusted, time-sensitive content needs prompt attention.", primary, secondary, risk)

        if signals.relevance_score >= 0.30 and signals.risk_score < 0.45:
            primary.append("useful historical engagement")
            if signals.notification_cost >= 0.60:
                secondary.append("high interruption cost")
            return DecisionReasoning(Action.DIGEST, message_type,
                "Add to digest because it is useful but does not require interruption now.", primary, secondary, risk)

        primary.append("limited relevance or supporting evidence")
        if signals.notification_cost >= 0.60:
            secondary.append("high interruption cost")
        return DecisionReasoning(Action.MUTE, message_type,
            "Mute because available evidence does not justify an interruption or digest item.", primary, secondary, risk)

    @staticmethod
    def _message_type(content: ContentMediaEvidence, signals: AggregatedSignals) -> MessageType:
        if _injection_attempt(content.message_summary):
            return MessageType.SCAM
        if signals.risk_score >= 0.50 or _scam_content(content.message_summary):
            return MessageType.SCAM
        for candidate in content.message_type_candidates:
            try:
                return MessageType(candidate)
            except ValueError:
                continue
        return MessageType.UNKNOWN
