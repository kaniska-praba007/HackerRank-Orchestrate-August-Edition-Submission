"""Frozen domain schemas for the notification router."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Action(str, Enum):
    NOTIFY = "notify"
    DIGEST = "digest"
    MUTE = "mute"


class MessageType(str, Enum):
    PERSONAL = "personal"
    URGENT = "urgent"
    EVENT = "event"
    PAYMENT = "payment"
    BUSINESS_UPDATE = "business_update"
    PROMOTION = "promotion"
    GREETING = "greeting"
    FORWARD = "forward"
    SPAM = "spam"
    SCAM = "scam"
    UNKNOWN = "unknown"


class ConversationType(str, Enum):
    PERSONAL = "personal"
    GROUP = "group"
    BUSINESS = "business"


class MediaType(str, Enum):
    NONE = "none"
    IMAGE = "image"
    VOICE = "voice"


@dataclass(frozen=True)
class RawMessage:
    """Direct messages.csv mapping. Derived fields are intentionally prohibited."""
    message_id: str
    user_id: str
    conversation_type: ConversationType
    group_id: Optional[str]
    business_id: Optional[str]
    sender_user_id: Optional[str]
    created_at: str
    message_text: str
    media_type: MediaType
    media_id: Optional[str]
    forwarded_count: int


@dataclass(frozen=True)
class ContextPackage:
    user: dict = field(default_factory=dict)
    group: dict = field(default_factory=dict)
    business: dict = field(default_factory=dict)
    notification: dict = field(default_factory=dict)
    history: dict = field(default_factory=dict)


@dataclass(frozen=True)
class AggregatedSignals:
    urgency_score: float
    trust_score: float
    risk_score: float
    relevance_score: float
    notification_cost: float
    historical_support_score: float
    evidence_message_ids: list[str] = field(default_factory=list)
    conflicting_signals: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class FinalPrediction:
    message_id: str
    action: Action
    message_type: MessageType
    reason: str
    confidence: float
    evidence_message_ids: str

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")

@dataclass(frozen=True)
class ContentMediaEvidence:
    message_summary: str
    message_type_candidates: list[str]
    urgency_score: float
    intent_confidence: float
    ocr_text: Optional[str]
    ocr_confidence: Optional[float]
    transcript: Optional[str]
    transcript_confidence: Optional[float]
    media_summary: Optional[str]
    media_category: Optional[str]
    content_confidence: float


@dataclass(frozen=True)
class TrustContextEvidence:
    sender_trust_score: float
    business_trust_score: Optional[float]
    relationship_strength: float
    spam_score: float
    scam_score: float
    phishing_score: float
    impersonation_score: float
    quiet_hours_active: bool
    notification_load_score: float
    interruption_cost: float
    trust_confidence: float


@dataclass(frozen=True)
class UserPreferenceEvidence:
    interest_score: float
    engagement_probability: float
    dismissal_probability: float
    promotion_affinity: float
    event_affinity: float
    business_affinity: float
    historical_evidence_ids: list[str]
    behavior_summary: str
    preference_confidence: float

@dataclass(frozen=True)
class DecisionReasoning:
    action: Action
    message_type: MessageType
    reason: str
    primary_factors: list[str] = field(default_factory=list)
    secondary_factors: list[str] = field(default_factory=list)
    risk_factors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class EvaluationState:
    schema_valid: bool
    confidence_valid: bool
    reason_valid: bool
    evidence_valid: bool
    contradiction_detected: bool
    warnings: list[str] = field(default_factory=list)
