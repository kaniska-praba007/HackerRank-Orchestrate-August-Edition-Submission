"""Deterministic worker activation rules."""
from __future__ import annotations
from dataclasses import dataclass
from src.state.schemas import MediaType, RawMessage

@dataclass(frozen=True)
class ActivationPlan:
    workers: tuple[str, ...]
    skipped: tuple[str, ...]

class ActivationGate:
    def plan(self, message: RawMessage) -> ActivationPlan:
        workers = ("content_media", "trust_context", "user_preference")
        skipped = () if message.media_type is not MediaType.NONE else ("ocr", "transcription")
        return ActivationPlan(workers, skipped)
