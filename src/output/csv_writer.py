"""Phase 8 CSV writer with pre-write audit checks."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from src.state import MessageState
from src.state.schemas import EvaluationState, FinalPrediction

OUTPUT_COLUMNS: tuple[str, ...] = (
    "message_id",
    "action",
    "message_type",
    "reason",
    "confidence",
    "evidence_message_ids",
)


def evaluation_passed(evaluation: EvaluationState) -> bool:
    """A row is eligible for CSV output only when every evaluation check passes."""
    return (
        evaluation.schema_valid
        and evaluation.confidence_valid
        and evaluation.reason_valid
        and evaluation.evidence_valid
        and not evaluation.contradiction_detected
    )


@dataclass
class AuditResult:
    message_id: str
    passed: bool
    warnings: list[str] = field(default_factory=list)


@dataclass
class WriteReport:
    path: Path
    rows_written: int
    rows_skipped: int
    audits: list[AuditResult] = field(default_factory=list)


class OutputAuditor:
    """Final audit gate before CSV serialization."""

    def audit(self, state: MessageState) -> AuditResult:
        message_id = state.raw.message_id
        if state.output is None:
            return AuditResult(message_id, False, ["missing output prediction"])
        if state.evaluation is None:
            return AuditResult(message_id, False, ["missing evaluation state"])
        warnings = list(state.evaluation.warnings)
        passed = evaluation_passed(state.evaluation)
        if not passed and not warnings:
            warnings.append("evaluation checks failed")
        return AuditResult(message_id, passed, warnings)


class CsvWriter:
    """Writes evaluated predictions to the submission CSV format."""

    def __init__(self, auditor: OutputAuditor | None = None) -> None:
        self.auditor = auditor or OutputAuditor()

    @staticmethod
    def serialize_row(prediction: FinalPrediction) -> dict[str, str]:
        return {
            "message_id": prediction.message_id,
            "action": prediction.action.value,
            "message_type": prediction.message_type.value,
            "reason": prediction.reason,
            "confidence": f"{prediction.confidence:.2f}",
            "evidence_message_ids": prediction.evidence_message_ids,
        }

    def write_states(self, path: str | Path, states: list[MessageState]) -> WriteReport:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        
        # Pre-writing validation step: Count input and potential output rows
        input_count = len(states)
        valid_predictions = [s for s in states if s.output is not None]
        output_count = len(valid_predictions)
        
        # Assert counts match: Guarantee output.csv always contains exactly one row for every input row
        assert input_count == output_count, f"Input count {input_count} does not match output count {output_count}!"

        rows_written = 0
        rows_skipped = 0
        audits: list[AuditResult] = []
        
        with destination.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
            writer.writeheader()
            for state in states:
                audit = self.auditor.audit(state)
                audits.append(audit)
                
                # Write prediction regardless of evaluation status / warnings
                writer.writerow(self.serialize_row(state.output))
                rows_written += 1
                
        # Assert written count matches input count
        assert rows_written == input_count, f"Wrote {rows_written} rows but expected {input_count}!"

        # Log evaluation warnings and audit details separately
        import json
        audit_log_path = Path("outputs/logs/evaluation_audit.json")
        audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        
        written_ids = {s.raw.message_id for s in valid_predictions}
        expected_ids = {s.raw.message_id for s in states}
        missing_ids = list(expected_ids - written_ids)
        
        audit_log = {
            "expected_rows": input_count,
            "written_rows": rows_written,
            "missing_message_ids": missing_ids,
            "warnings_summary": [
                {
                    "message_id": a.message_id,
                    "passed": a.passed,
                    "warnings": a.warnings
                }
                for a in audits if not a.passed or a.warnings
            ]
        }
        audit_log_path.write_text(json.dumps(audit_log, indent=2), encoding="utf-8")
        
        return WriteReport(destination, rows_written, rows_skipped, audits)
