"""Phase 6 gate composition; it validates but never changes action/type."""
from __future__ import annotations
from .calibration import calibrate
from .contradiction import find_contradictions
from .validation import ValidationGate
from src.state.schemas import AggregatedSignals, DecisionReasoning, EvaluationState, FinalPrediction

class Evaluator:
    def __init__(self) -> None: self.validator = ValidationGate()
    def evaluate(self, prediction: FinalPrediction, reasoning: DecisionReasoning, signals: AggregatedSignals, valid_evidence_ids: set[str]) -> tuple[EvaluationState, float]:
        state = self.validator.validate(prediction, reasoning, valid_evidence_ids)
        contradictions = find_contradictions(signals, reasoning)
        if contradictions:
            state = EvaluationState(state.schema_valid, state.confidence_valid, state.reason_valid, state.evidence_valid, True, list(dict.fromkeys(state.warnings + contradictions)))
        return state, calibrate(prediction.confidence, state)
