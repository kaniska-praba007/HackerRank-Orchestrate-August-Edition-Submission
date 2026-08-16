import json
import tempfile
import unittest
from pathlib import Path

from src.evaluation.offline_eval import OfflineEvaluator, parse_evidence_ids, score_prediction
from src.ingestion import load_sample_examples
from src.analysts.content_media import ContentMediaAnalyst
from src.analysts.trust_context import TrustContextAnalyst
from src.analysts.user_preference import UserPreferenceAnalyst
from src.cache import DiskCache
from src.context import ContextBuilder
from src.ingestion import load_dataset
from src.ingestion.joins import DatasetJoins
from src.media import MediaLoader, OcrService, TranscriptionService
from src.orchestrator import RouterOrchestrator
from src.state.schemas import Action, FinalPrediction, MessageType

ROOT = Path(__file__).resolve().parents[1]


class OfflineEvalTests(unittest.TestCase):
    def test_sample_messages_load_with_labels(self):
        examples = load_sample_examples(ROOT / "dataset")
        self.assertGreaterEqual(len(examples), 20)
        self.assertEqual(examples[0].expected_action, Action.NOTIFY)

    def test_evidence_scoring_handles_none_and_lists(self):
        self.assertEqual(parse_evidence_ids("none"), set())
        self.assertEqual(parse_evidence_ids("message_0001;message_0002"), {"message_0001", "message_0002"})

    def test_score_prediction_tracks_action_type_and_evidence(self):
        example = load_sample_examples(ROOT / "dataset")[0]
        prediction = FinalPrediction(
            example.message.message_id,
            example.expected_action,
            example.expected_message_type,
            example.expected_reason,
            example.expected_confidence,
            example.expected_evidence_message_ids,
        )
        score = score_prediction(example, prediction)
        self.assertTrue(score.action_match)
        self.assertTrue(score.type_match)
        self.assertEqual(score.confidence_error, 0.0)
        self.assertTrue(score.evidence_exact)

    def test_offline_eval_runs_on_sample_messages(self):
        bundle = load_dataset(ROOT / "dataset")
        joins = DatasetJoins.from_bundle(bundle)
        examples = load_sample_examples(ROOT / "dataset")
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
            report = OfflineEvaluator(router).evaluate(examples[:3])
            cache.close()
        self.assertEqual(report.total, 3)
        self.assertGreaterEqual(report.action_accuracy, 0.0)
        self.assertLessEqual(report.action_accuracy, 1.0)
        self.assertEqual(len(report.rows), 3)

    def test_offline_eval_report_is_json_serializable(self):
        bundle = load_dataset(ROOT / "dataset")
        joins = DatasetJoins.from_bundle(bundle)
        examples = load_sample_examples(ROOT / "dataset")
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
            report = OfflineEvaluator(router).evaluate(examples[:2])
            cache.close()
        payload = json.dumps(report.to_dict())
        self.assertIn("action_accuracy", payload)


if __name__ == "__main__":
    unittest.main()
