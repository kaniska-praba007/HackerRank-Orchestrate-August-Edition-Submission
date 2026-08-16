"""Offline evaluation against sample_messages.csv ground truth."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from src.ingestion.sample_loader import SampleExample
from src.orchestrator import RouterOrchestrator
from src.state.schemas import FinalPrediction


def parse_evidence_ids(value: str) -> set[str]:
    cleaned = (value or "").strip()
    if not cleaned or cleaned.lower() == "none":
        return set()
    return {part.strip() for part in cleaned.split(";") if part.strip()}


@dataclass(frozen=True)
class SampleScore:
    message_id: str
    action_match: bool
    type_match: bool
    confidence_error: float
    evidence_exact: bool
    evidence_recall: float
    predicted_action: str
    expected_action: str
    predicted_type: str
    expected_type: str


@dataclass
class OfflineEvalReport:
    total: int
    action_accuracy: float
    type_accuracy: float
    joint_accuracy: float
    mean_confidence_error: float
    evidence_exact_rate: float
    mean_evidence_recall: float
    rows: list[SampleScore] = field(default_factory=list)

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["action_accuracy"] = round(self.action_accuracy, 4)
        payload["type_accuracy"] = round(self.type_accuracy, 4)
        payload["joint_accuracy"] = round(self.joint_accuracy, 4)
        payload["mean_confidence_error"] = round(self.mean_confidence_error, 4)
        payload["evidence_exact_rate"] = round(self.evidence_exact_rate, 4)
        payload["mean_evidence_recall"] = round(self.mean_evidence_recall, 4)
        for row in payload["rows"]:
            row["confidence_error"] = round(row["confidence_error"], 4)
            row["evidence_recall"] = round(row["evidence_recall"], 4)
        return payload


def score_prediction(example: SampleExample, prediction: FinalPrediction) -> SampleScore:
    expected_ids = parse_evidence_ids(example.expected_evidence_message_ids)
    predicted_ids = parse_evidence_ids(prediction.evidence_message_ids)
    if not expected_ids:
        recall = 1.0 if not predicted_ids else 0.0
        exact = not predicted_ids
    else:
        recall = len(expected_ids & predicted_ids) / len(expected_ids)
        exact = expected_ids == predicted_ids
    return SampleScore(
        message_id=example.message.message_id,
        action_match=prediction.action is example.expected_action,
        type_match=prediction.message_type is example.expected_message_type,
        confidence_error=abs(prediction.confidence - example.expected_confidence),
        evidence_exact=exact,
        evidence_recall=recall,
        predicted_action=prediction.action.value,
        expected_action=example.expected_action.value,
        predicted_type=prediction.message_type.value,
        expected_type=example.expected_message_type.value,
    )


class OfflineEvaluator:
    """Runs the router on sample messages and scores action, type, confidence, and evidence."""

    def __init__(self, router: RouterOrchestrator) -> None:
        self.router = router

    def evaluate(self, examples: list[SampleExample]) -> OfflineEvalReport:
        rows: list[SampleScore] = []
        for example in examples:
            state = self.router.process(example.message)
            if state.output is None:
                raise RuntimeError(f"router produced no output for {example.message.message_id}")
            rows.append(score_prediction(example, state.output))
        total = len(rows)
        if total == 0:
            return OfflineEvalReport(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, [])
        action_hits = sum(row.action_match for row in rows)
        type_hits = sum(row.type_match for row in rows)
        joint_hits = sum(row.action_match and row.type_match for row in rows)
        return OfflineEvalReport(
            total=total,
            action_accuracy=action_hits / total,
            type_accuracy=type_hits / total,
            joint_accuracy=joint_hits / total,
            mean_confidence_error=sum(row.confidence_error for row in rows) / total,
            evidence_exact_rate=sum(row.evidence_exact for row in rows) / total,
            mean_evidence_recall=sum(row.evidence_recall for row in rows) / total,
            rows=rows,
        )


def write_report(report: OfflineEvalReport, path: str | Path) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    return destination


def format_summary(report: OfflineEvalReport) -> str:
    return (
        f"Offline eval ({report.total} samples): "
        f"action={report.action_accuracy:.1%}, "
        f"type={report.type_accuracy:.1%}, "
        f"joint={report.joint_accuracy:.1%}, "
        f"confidence MAE={report.mean_confidence_error:.3f}, "
        f"evidence exact={report.evidence_exact_rate:.1%}, "
        f"evidence recall={report.mean_evidence_recall:.1%}"
    )
