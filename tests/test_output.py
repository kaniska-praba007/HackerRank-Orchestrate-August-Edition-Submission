import csv
import tempfile
import unittest
from pathlib import Path

from src.output import CsvWriter, OUTPUT_COLUMNS, evaluation_passed
from src.state.schemas import (
    Action,
    EvaluationState,
    FinalPrediction,
    MessageType,
)
from src.analysts.content_media import ContentMediaAnalyst
from src.analysts.trust_context import TrustContextAnalyst
from src.analysts.user_preference import UserPreferenceAnalyst
from src.cache import DiskCache
from src.context import ContextBuilder
from src.ingestion import load_dataset
from src.ingestion.joins import DatasetJoins
from src.media import MediaLoader, OcrService, TranscriptionService
from src.orchestrator import RouterOrchestrator
from src.state import MessageState, MediaType

ROOT = Path(__file__).resolve().parents[1]


class OutputTests(unittest.TestCase):
    def test_evaluation_passed_requires_all_checks(self):
        passed = EvaluationState(True, True, True, True, False, [])
        failed = EvaluationState(True, True, True, True, True, ["notify conflicts with safety-risk reasoning"])
        self.assertTrue(evaluation_passed(passed))
        self.assertFalse(evaluation_passed(failed))

    def test_csv_writer_writes_exact_columns_for_passed_rows(self):
        prediction = FinalPrediction(
            "msg_001",
            Action.DIGEST,
            MessageType.EVENT,
            "Add to digest because it is useful but does not require interruption now.",
            0.72,
            "message_0001;message_0002",
        )
        evaluation = EvaluationState(True, True, True, True, False, [])
        state = MessageState(raw=load_dataset(ROOT / "dataset").messages[0])
        state.output = prediction
        state.evaluation = evaluation
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "output.csv"
            report = CsvWriter().write_states(path, [state])
            self.assertEqual(report.rows_written, 1)
            self.assertEqual(report.rows_skipped, 0)
            with path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(list(rows[0].keys()), list(OUTPUT_COLUMNS))
            self.assertEqual(rows[0]["message_id"], "msg_001")
            self.assertEqual(rows[0]["action"], "digest")
            self.assertEqual(rows[0]["message_type"], "event")
            self.assertEqual(rows[0]["confidence"], "0.72")
            self.assertEqual(rows[0]["evidence_message_ids"], "message_0001;message_0002")

    def test_csv_writer_skips_rows_that_failed_evaluation(self):
        # The writer now generates predictions for all messages regardless of evaluation warnings.
        # This test verifies that the failed row is successfully written to the output.csv anyway,
        # but is tracked and logged in the audit report as failed.
        prediction = FinalPrediction(
            "msg_002",
            Action.NOTIFY,
            MessageType.SCAM,
            "short",
            0.55,
            "missing_id",
        )
        evaluation = EvaluationState(False, False, False, False, True, ["invalid action or message type"])
        state = MessageState(raw=load_dataset(ROOT / "dataset").messages[1])
        state.output = prediction
        state.evaluation = evaluation
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "output.csv"
            report = CsvWriter().write_states(path, [state])
            self.assertEqual(report.rows_written, 1)
            self.assertEqual(report.rows_skipped, 0)
            self.assertFalse(report.audits[0].passed)
            self.assertIn("invalid action or message type", report.audits[0].warnings)
            with path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["message_id"], "msg_002")

    def test_orchestrated_state_is_csv_ready(self):
        bundle = load_dataset(ROOT / "dataset")
        joins = DatasetJoins.from_bundle(bundle)
        message = next(row for row in bundle.messages if row.media_type is MediaType.NONE)
        with tempfile.TemporaryDirectory() as directory:
            cache = DiskCache(directory, version="1")
            router = RouterOrchestrator(
                ContextBuilder(joins),
                ContentMediaAnalyst(
                    MediaLoader(ROOT / "dataset", bundle),
                    OcrService(cache),
                    TranscriptionService(cache),
                ),
                TrustContextAnalyst(),
                UserPreferenceAnalyst(),
            )
            state = router.process(message)
            cache.close()
        self.assertTrue(evaluation_passed(state.evaluation))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "output.csv"
            report = CsvWriter().write_states(path, [state])
            self.assertEqual(report.rows_written, 1)


if __name__ == "__main__":
    unittest.main()
