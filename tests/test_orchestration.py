import tempfile
import unittest
from pathlib import Path
from src.analysts.content_media import ContentMediaAnalyst
from src.analysts.trust_context import TrustContextAnalyst
from src.analysts.user_preference import UserPreferenceAnalyst
from src.cache import DiskCache
from src.context import ContextBuilder
from src.ingestion import load_dataset
from src.ingestion.joins import DatasetJoins
from src.media import MediaLoader, OcrService, TranscriptionService
from src.orchestrator import RouterOrchestrator
from src.state import MediaType

ROOT = Path(__file__).resolve().parents[1]
class OrchestrationTests(unittest.TestCase):
    def test_text_message_runs_to_evaluated_prediction(self):
        bundle=load_dataset(ROOT/'dataset'); joins=DatasetJoins.from_bundle(bundle)
        message=next(row for row in bundle.messages if row.media_type is MediaType.NONE)
        with tempfile.TemporaryDirectory() as directory:
            cache=DiskCache(directory, version='1')
            router=RouterOrchestrator(ContextBuilder(joins), ContentMediaAnalyst(MediaLoader(ROOT/'dataset', bundle), OcrService(cache), TranscriptionService(cache)), TrustContextAnalyst(), UserPreferenceAnalyst())
            state=router.process(message); cache.close()
        self.assertIsNotNone(state.output); self.assertTrue(state.evaluation.schema_valid)
        self.assertEqual(state.execution_trace['workers_skipped'], ['ocr', 'transcription'])
        self.assertEqual(set(state.execution_trace['workers_executed']), {'context_builder','content_media','trust_context','user_preference'})
if __name__ == '__main__': unittest.main()
