import tempfile
import unittest
from pathlib import Path
from src.cache import DiskCache
from src.ingestion import load_dataset
from src.media import MediaLoader, OcrService, TranscriptionService
from src.state import MediaType

ROOT = Path(__file__).resolve().parents[1]

class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = load_dataset(ROOT / "dataset")
        cls.loader = MediaLoader(ROOT / "dataset", cls.bundle)

    def test_resolves_declared_media_only(self):
        image = next(message for message in self.bundle.messages if message.media_type is MediaType.IMAGE)
        resolved = self.loader.resolve(image)
        self.assertIsNotNone(resolved)
        self.assertTrue(resolved.is_file())

    def test_local_ocr_extracts_text_and_is_cached(self):
        image_path = ROOT / "dataset" / "media" / "images" / "img_001.jpg"
        with tempfile.TemporaryDirectory() as directory:
            cache = DiskCache(directory, version="1")
            service = OcrService(cache)
            first = service.analyze(image_path)
            second = service.analyze(image_path)
            cache.close()
        self.assertEqual(first.status, "ok")
        self.assertTrue(first.text)
        self.assertTrue(second.cache_hit)

    def test_local_transcription_extracts_text(self):
        voice = next(message for message in self.bundle.messages if message.media_type is MediaType.VOICE)
        with tempfile.TemporaryDirectory() as directory:
            cache = DiskCache(directory, version="1")
            result = TranscriptionService(cache).analyze(self.loader.resolve(voice))
            cache.close()
        self.assertEqual(result.status, "ok")
        self.assertTrue(result.text)

if __name__ == "__main__":
    unittest.main()
