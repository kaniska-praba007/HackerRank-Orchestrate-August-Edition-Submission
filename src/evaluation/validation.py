"""Evaluation contracts run before the output layer."""
from __future__ import annotations
from src.state.schemas import Action, DecisionReasoning, EvaluationState, FinalPrediction, MessageType

class ValidationGate:
    def validate(self, prediction: FinalPrediction, reasoning: DecisionReasoning, valid_evidence_ids: set[str]) -> EvaluationState:
        warnings: list[str] = []
        schema_valid = isinstance(prediction.action, Action) and isinstance(prediction.message_type, MessageType)
        confidence_valid = 0.0 <= prediction.confidence <= 1.0
        reason_valid = len(prediction.reason.strip()) >= 12 and prediction.reason == reasoning.reason
        supplied = [] if prediction.evidence_message_ids == "none" else prediction.evidence_message_ids.split(";")
        evidence_valid = all(identifier in valid_evidence_ids for identifier in supplied)
        contradiction = prediction.action is Action.NOTIFY and (reasoning.message_type in {MessageType.SCAM, MessageType.SPAM} or "safety-risk" in prediction.reason)
        if not schema_valid: warnings.append("invalid action or message type")
        if not confidence_valid: warnings.append("confidence outside [0, 1]")
        if not reason_valid: warnings.append("reason is missing, generic, or inconsistent")
        if not evidence_valid: warnings.append("evidence contains unknown message IDs")
        if contradiction: warnings.append("notify conflicts with safety-risk reasoning")
        return EvaluationState(schema_valid, confidence_valid, reason_valid, evidence_valid, contradiction, warnings)
