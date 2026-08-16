"""Fallback evidence factories; they preserve ownership boundaries."""
from __future__ import annotations
from src.state.schemas import ContentMediaEvidence, TrustContextEvidence, UserPreferenceEvidence

def content_fallback() -> ContentMediaEvidence:
    return ContentMediaEvidence("Message analysis unavailable", ["unknown"], 0.0, 0.0, None, None, None, None, None, None, 0.0)

def trust_fallback() -> TrustContextEvidence:
    return TrustContextEvidence(0.0, None, 0.0, 0.0, 0.0, 0.0, 0.0, False, 0.0, 0.5, 0.0)

def preference_fallback() -> UserPreferenceEvidence:
    return UserPreferenceEvidence(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, [], "Preference analysis unavailable.", 0.0)
