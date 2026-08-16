"""Small deterministic calibration adjustment based on evaluation outcomes."""
from __future__ import annotations
from src.state.schemas import EvaluationState

def calibrate(confidence: float, evaluation: EvaluationState) -> float:
    penalty = 0.20 if evaluation.contradiction_detected else 0.0
    penalty += 0.10 if not evaluation.evidence_valid else 0.0
    penalty += 0.10 if not evaluation.reason_valid else 0.0
    return max(0.0, min(1.0, confidence - penalty))
