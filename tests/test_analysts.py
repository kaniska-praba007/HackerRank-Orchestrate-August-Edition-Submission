import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from src.analysts.content_media import ContentMediaAnalyst
from src.analysts.trust_context import TrustContextAnalyst
from src.analysts.user_preference import UserPreferenceAnalyst
from src.cache import DiskCache
from src.context import ContextBuilder
from src.ingestion import load_dataset
from src.ingestion.joins import DatasetJoins
from src.media import MediaLoader, OcrService, TranscriptionService

ROOT = Path(__file__).resolve().parents[1]

class AnalystTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = load_dataset(ROOT / "dataset")
        cls.joins = DatasetJoins.from_bundle(cls.bundle)
        cls.message = cls.bundle.messages[0]
        cls.context = ContextBuilder(cls.joins).build(cls.message)

    def test_analysts_emit_evidence_without_actions(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = DiskCache(directory, version="1")
            content = ContentMediaAnalyst(MediaLoader(ROOT / "dataset", self.bundle), OcrService(cache), TranscriptionService(cache)).analyze(self.message)
            cache.close()
        trust = TrustContextAnalyst().analyze(self.message, self.context)
        preference = UserPreferenceAnalyst().analyze(self.message, self.context)
        for value in (asdict(content), asdict(trust), asdict(preference)):
            self.assertNotIn("action", value)
            self.assertNotIn("notify", value)
            self.assertNotIn("digest", value)
            self.assertNotIn("mute", value)

    def test_evidence_has_valid_bounded_scores(self):
        trust = TrustContextAnalyst().analyze(self.message, self.context)
        self.assertTrue(all(0 <= value <= 1 for value in (trust.sender_trust_score, trust.spam_score, trust.scam_score, trust.interruption_cost)))

if __name__ == "__main__":
    unittest.main()
