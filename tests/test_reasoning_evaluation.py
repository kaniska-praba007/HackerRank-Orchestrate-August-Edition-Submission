import tempfile
import unittest
from pathlib import Path
from src.analysts.content_media import ContentMediaAnalyst
from src.analysts.trust_context import TrustContextAnalyst
from src.analysts.user_preference import UserPreferenceAnalyst
from src.cache import DiskCache
from src.context import ContextBuilder
from src.evaluation import Evaluator
from src.ingestion import load_dataset
from src.ingestion.joins import DatasetJoins
from src.media import MediaLoader, OcrService, TranscriptionService
from src.reasoning import ConfidenceEngine, DecisionReasoner, EvidenceAggregator
from src.state.schemas import FinalPrediction

ROOT = Path(__file__).resolve().parents[1]

class ReasoningEvaluationTests(unittest.TestCase):
    def test_evidence_to_evaluation_flow(self):
        bundle = load_dataset(ROOT / "dataset"); joins = DatasetJoins.from_bundle(bundle)
        message = bundle.messages[0]; context = ContextBuilder(joins).build(message)
        with tempfile.TemporaryDirectory() as directory:
            cache = DiskCache(directory, version="1")
            content = ContentMediaAnalyst(MediaLoader(ROOT / "dataset", bundle), OcrService(cache), TranscriptionService(cache)).analyze(message)
            cache.close()
        trust = TrustContextAnalyst().analyze(message, context); preference = UserPreferenceAnalyst().analyze(message, context)
        signals = EvidenceAggregator().aggregate(content, trust, preference)
        reasoning = DecisionReasoner().decide(signals, content)
        confidence = ConfidenceEngine().calculate(signals, content, trust, preference)
        prediction = FinalPrediction(message.message_id, reasoning.action, reasoning.message_type, reasoning.reason, confidence, ";".join(signals.evidence_message_ids) or "none")
        valid_ids = {row["message_id"] for row in joins.history_by_user.get(message.user_id, [])}
        evaluation, calibrated = Evaluator().evaluate(prediction, reasoning, signals, valid_ids)
        self.assertTrue(evaluation.schema_valid); self.assertTrue(evaluation.confidence_valid); self.assertTrue(evaluation.reason_valid)
        self.assertGreaterEqual(calibrated, 0.0); self.assertLessEqual(calibrated, 1.0)

if __name__ == "__main__": unittest.main()
