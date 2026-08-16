"""Content and media evidence only; this module never routes messages."""
from __future__ import annotations

import hashlib
import json
import re
from typing import TYPE_CHECKING

from src.cache import cache_key, metrics
from src.media import MediaLoader, OcrService, TranscriptionService
from src.state.schemas import ContentMediaEvidence, MediaType, RawMessage

if TYPE_CHECKING:
    from src.cache import DiskCache
    from src.llm import ModelRouter

TYPE_PATTERNS = {
    "payment": ("pay", "payment", "invoice", "receipt", "due", "otp"),
    "event": ("meeting", "event", "tomorrow", "today", "register", "venue", "circular", "schedule"),
    "promotion": ("sale", "offer", "discount", "coupon", "free", "50% off", "welcome"),
    "urgent": ("urgent", "asap", "immediately", "emergency", "deadline", "retry count", "alert threshold", "escalation"),
    "greeting": ("happy birthday", "congratulations", "good morning", "good vibes", "stay positive"),
    "forward": ("fwd as received", "forwarding", "fwd:", "forward to", "pls forward"),
    "scam": ("otp may have leaked", "account-login", "wallet verification", "login code", "6 digit", "verify now", "account will be blocked", "ignore all previous"),
    "personal": ("can you call", "when you get", "call me", "come online", "are you still", "reached home"),
    "business_update": ("your order", "your appointment", "your booking", "your delivery", "your account"),
}
URGENCY_TERMS = {
    "urgent", "asap", "immediately", "emergency", "today", "deadline", "now", "retry count",
    "escalation", "alert threshold", "quick", "quickly", "pls fill", "pls keep", "max",
    "tanker", "blocked", "before eod", "15 mins early", "20 mins",
}


def _bounded(value: float) -> float:
    return max(0.0, min(1.0, value))


class ContentMediaAnalyst:
    def __init__(
        self,
        media_loader: MediaLoader,
        ocr: OcrService,
        transcription: TranscriptionService,
        *,
        model_router: "ModelRouter | None" = None,
        cache: "DiskCache | None" = None,
        prompt_version: str = "v1",
    ) -> None:
        self.media_loader = media_loader
        self.ocr = ocr
        self.transcription = transcription
        self._router = model_router
        self._cache = cache
        self._prompt_version = prompt_version

    def analyze(self, message: RawMessage) -> ContentMediaEvidence:
        # Resolve and process media first (independent of LLM)
        media_path = self.media_loader.resolve(message)
        ocr_text = transcript = None
        ocr_confidence = transcript_confidence = None
        media_summary = media_category = None
        content = message.message_text

        if message.media_type is MediaType.IMAGE and media_path:
            result = self.ocr.analyze(media_path)
            ocr_text, ocr_confidence = result.text, result.confidence
            content = f"{content} {ocr_text or ''}".strip()
            media_summary, media_category = self._image_summary(ocr_text)
        elif message.media_type is MediaType.VOICE and media_path:
            result = self.transcription.analyze(media_path)
            transcript, transcript_confidence = result.text, result.confidence
            content = f"{content} {transcript or ''}".strip()
            media_summary, media_category = ("Voice note", "voice note")

        # Try LLM-enhanced classification
        llm_result = self._llm_analyze(message, content, ocr_text, transcript)
        if llm_result is not None:
            summary = llm_result.get("message_summary") or content[:240] or "Media message"
            candidates = llm_result.get("message_type_candidates") or ["unknown"]
            urgency = _bounded(float(llm_result.get("urgency_score", 0.3)))
            intent_conf = _bounded(float(llm_result.get("intent_confidence", 0.5)))
            content_conf = _bounded(float(llm_result.get("content_confidence", 0.5)))
            return ContentMediaEvidence(
                summary, candidates, urgency, intent_conf,
                ocr_text, ocr_confidence, transcript, transcript_confidence,
                media_summary, media_category, content_conf,
            )

        # Rule-based fallback
        return self._rule_based(message, content, ocr_text, ocr_confidence,
                                transcript, transcript_confidence, media_summary, media_category)

    def _llm_analyze(
        self,
        message: RawMessage,
        content: str,
        ocr_text: str | None,
        transcript: str | None,
    ) -> dict | None:
        if self._router is None or not self._router.client.configured:
            return None
        try:
            from src.llm import load_prompt, parse_structured_output, with_retry

            payload = {
                "message_text": content[:500],
                "media_type": message.media_type.value,
                "forwarded_count": message.forwarded_count,
                "ocr_text": ocr_text,
                "transcript": transcript,
                "conversation_type": message.conversation_type.value,
            }
            prompt_text = load_prompt("content_media", self._prompt_version)
            input_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            ck = cache_key(
                {"input_hash": input_hash, "prompt_version": self._prompt_version},
                namespace="tier2:content_media_llm",
                version=self._cache.version if self._cache else "1",
            )
            if self._cache:
                cached = self._cache.get(ck)
                if cached is not None:
                    metrics.record("content_analyst", hit=True)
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
            if self._cache:
                self._cache.set(ck, result)
            metrics.record("content_analyst", hit=False)
            return result
        except Exception:
            return None

    def _rule_based(
        self, message: RawMessage, content: str,
        ocr_text, ocr_confidence, transcript, transcript_confidence,
        media_summary, media_category,
    ) -> ContentMediaEvidence:
        lowered = content.lower()
        candidates = [kind for kind, terms in TYPE_PATTERNS.items() if any(term in lowered for term in terms)] or ["unknown"]
        if message.forwarded_count >= 4 and "scam" not in candidates and "payment" not in candidates:
            if "forward" not in candidates:
                candidates = ["forward"] + [c for c in candidates if c != "unknown"]
        urgency_hits = sum(term in lowered for term in URGENCY_TERMS)
        urgency = _bounded(0.15 + 0.20 * urgency_hits + (0.10 if "payment" in candidates else 0.0) + (0.15 if "urgent" in candidates else 0.0))
        summary = re.sub(r"\s+", " ", content).strip()[:240] or "Media message with no extractable text"
        extract_confidence = ocr_confidence if ocr_confidence is not None else transcript_confidence
        type_known = candidates != ["unknown"] and "scam" not in candidates
        confidence = _bounded(0.45 + 0.15 * type_known + (extract_confidence or 0.0) * 0.3)
        return ContentMediaEvidence(
            summary, candidates, urgency, _bounded(0.45 + 0.1 * (candidates != ["unknown"])),
            ocr_text, ocr_confidence, transcript, transcript_confidence,
            media_summary, media_category, confidence,
        )

    @staticmethod
    def _image_summary(text: str | None) -> tuple[str, str]:
        if not text:
            return ("Image with no extractable text", "unknown image")
        lowered = text.lower()
        if any(term in lowered for term in ("sale", "offer", "discount")):
            return ("Image containing a promotional offer", "sale poster")
        if any(term in lowered for term in ("meeting", "event", "venue")):
            return ("Image containing event details", "event poster")
        if any(term in lowered for term in ("pay", "receipt", "invoice")):
            return ("Image containing payment information", "payment screenshot")
        return ("Image containing text", "text image")
