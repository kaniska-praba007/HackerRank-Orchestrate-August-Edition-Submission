"""Explicit contradiction checks independent of schema validation."""
from __future__ import annotations
from src.state.schemas import Action, AggregatedSignals, DecisionReasoning

def find_contradictions(signals: AggregatedSignals, reasoning: DecisionReasoning) -> list[str]:
    contradictions = list(signals.conflicting_signals)
    if reasoning.action is Action.NOTIFY and signals.risk_score >= 0.50:
        contradictions.append("notify selected despite elevated risk")
    return contradictions
