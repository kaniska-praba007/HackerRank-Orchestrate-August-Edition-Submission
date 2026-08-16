"""Trust, safety, and interruption evidence only; no user-interest prediction."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import TYPE_CHECKING


from src.cache import cache_key, metrics
from src.state.schemas import ContextPackage, RawMessage, TrustContextEvidence

if TYPE_CHECKING:
    from src.cache import DiskCache
    from src.llm import ModelRouter

RISK_TERMS = {"otp", "password", "verify", "fee", "claim", "click", "link", "prize"}
PHISHING_TERMS = {"otp", "password", "verify", "click", "link"}


def _number(row: dict, key: str) -> float:
    try:
        return float(row.get(key, 0) or 0)
    except (ValueError, TypeError):
        return 0.0


def _bounded(value: float) -> float:
    return max(0.0, min(1.0, value))


class TrustContextAnalyst:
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

    def analyze(self, message: RawMessage, context: ContextPackage) -> TrustContextEvidence:
        llm_result = self._llm_analyze(message, context)
        if llm_result is not None:
            return TrustContextEvidence(
                sender_trust_score=_bounded(float(llm_result.get("sender_trust_score", 0.5))),
                business_trust_score=(_bounded(float(llm_result["business_trust_score"])) if llm_result.get("business_trust_score") is not None else None),
                relationship_strength=_bounded(float(llm_result.get("relationship_strength", 0.5))),
                spam_score=_bounded(float(llm_result.get("spam_score", 0.1))),
                scam_score=_bounded(float(llm_result.get("scam_score", 0.1))),
                phishing_score=_bounded(float(llm_result.get("phishing_score", 0.1))),
                impersonation_score=_bounded(float(llm_result.get("impersonation_score", 0.1))),
                quiet_hours_active=self._quiet_hours(context.user.get("do_not_disturb_window", ""), message.created_at),
                notification_load_score=_bounded(float(llm_result.get("notification_load_score", 0.3))),
                interruption_cost=_bounded(float(llm_result.get("interruption_cost", 0.4))),
                trust_confidence=_bounded(float(llm_result.get("trust_confidence", 0.7))),
            )
        return self._rule_based(message, context)

    def _llm_analyze(self, message: RawMessage, context: ContextPackage) -> dict | None:
        if self._router is None or not self._router.client.configured:
            return None
        try:
            from src.cache import cache_key
            from src.llm import load_prompt, parse_structured_output, with_retry

            business = context.business
            summaries = context.notification.get("daily_summaries", [])
            load_7d = _bounded(sum(_number(r, "notifications_sent") for r in summaries[-7:]) / 140)

            payload = {
                "message_text": message.message_text[:300],
                "forwarded_count": message.forwarded_count,
                "conversation_type": message.conversation_type.value,
                "sender": {
                    "verified": business.get("verified", "").strip().lower() in {"1", "true", "yes"},
                    "reports_30d": int(float(business.get("user_reports_30d", 0) or 0)),
                    "relationship": bool(business.get("relationship") or message.sender_user_id),
                    "official_domain": business.get("official_domain"),
                    "domain_used_by_sender": business.get("domain_used_by_sender"),
                },
                "quiet_hours_active": self._quiet_hours(context.user.get("do_not_disturb_window", ""), message.created_at),
                "notification_load_7d": round(load_7d, 3),
            }
            prompt_text = load_prompt("trust_context", self._prompt_version)
            input_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            ck = cache_key(
                {"input_hash": input_hash, "prompt_version": self._prompt_version},
                namespace="tier2:trust_context_llm",
                version=self._cache.version if self._cache else "1",
            )
            if self._cache:
                cached = self._cache.get(ck)
                if cached is not None:
                    metrics.record("trust_analyst", hit=True)
                    return cached

            raw = with_retry(
                lambda: self._router.generate(
                    "classification",
                    json.dumps(payload),
                    system_instruction=prompt_text,
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
                max_attempts=2,
            )
            result = parse_structured_output(raw)
            # business_trust_score only relevant for business conversations
            if message.business_id is None:
                result["business_trust_score"] = None
            if self._cache:
                self._cache.set(ck, result)
            metrics.record("trust_analyst", hit=False)
            return result
        except Exception:
            return None

    def _rule_based(self, message: RawMessage, context: ContextPackage) -> TrustContextEvidence:
        business, group = context.business, context.group
        verified = business.get("verified", "").strip().lower() in {"1", "true", "yes"}
        reports = _number(business, "user_reports_30d")
        relationship = 0.75 if business.get("relationship") else (0.55 if message.sender_user_id else 0.30)
        sender_trust = _bounded(relationship + (0.15 if verified else 0.0) - min(0.45, reports / 20))
        business_trust = _bounded(0.45 + (0.25 if verified else 0.0) - min(0.4, reports / 20)) if message.business_id else None
        lowered = message.message_text.lower()
        risk_matches = sum(term in lowered for term in RISK_TERMS)
        phishing_matches = sum(term in lowered for term in PHISHING_TERMS)
        domain_mismatch = bool(
            business.get("official_domain") and business.get("domain_used_by_sender") and
            business.get("official_domain") != business.get("domain_used_by_sender")
        )
        spam = _bounded(0.05 + 0.10 * risk_matches + (0.15 if message.forwarded_count >= 5 else 0.0))
        scam = _bounded(0.05 + 0.18 * risk_matches + (0.30 if domain_mismatch else 0.0) + min(0.2, reports / 20))
        phishing = _bounded(0.05 + 0.20 * phishing_matches + (0.25 if domain_mismatch else 0.0))
        impersonation = _bounded(0.1 + (0.3 if domain_mismatch else 0.0))
        quiet = self._quiet_hours(context.user.get("do_not_disturb_window", ""), message.created_at)
        summaries = context.notification.get("daily_summaries", [])
        load = _bounded(sum(_number(row, "notifications_sent") for row in summaries[-7:]) / 140)
        interrupted = _bounded(
            0.15 + 0.45 * load + (0.25 if quiet else 0.0) +
            (0.15 if group.get("membership", {}).get("group_muted_by_user") in {"1", "true"} else 0.0)
        )
        return TrustContextEvidence(sender_trust, business_trust, relationship, spam, scam, phishing, impersonation, quiet, load, interrupted, 0.7)

    @staticmethod
    def _quiet_hours(window: str, created_at: str) -> bool:
        try:
            start, end = window.split("-")
            start_hour, end_hour = int(start[:2]), int(end[:2])
            hour = datetime.fromisoformat(created_at).hour
            return hour >= start_hour or hour < end_hour if start_hour > end_hour else start_hour <= hour < end_hour
        except (ValueError, AttributeError):
            return False
