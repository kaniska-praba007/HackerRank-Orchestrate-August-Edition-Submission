import tempfile
import unittest
from pathlib import Path
from src.cache import DiskCache, cache_key
from src.ingestion import load_dataset
from src.state import MessageState

ROOT = Path(__file__).resolve().parents[1]

class FoundationTests(unittest.TestCase):
    def test_dataset_loads(self):
        bundle = load_dataset(ROOT / "dataset")
        self.assertGreater(len(bundle.messages), 0)
        self.assertEqual(len(bundle.context_tables), 10)

    def test_state_root_contract(self):
        self.assertEqual(len(MessageState.root_sections()), 10)
        self.assertEqual(MessageState.root_sections()[0], "raw")

    def test_disk_cache_is_versioned(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = DiskCache(directory, version="1")
            key = cache_key({"message_id": "m1"}, namespace="tier1", version="1")
            cache.set(key, {"action": "digest"})
            self.assertEqual(cache.get(key), {"action": "digest"})
            cache.close()

if __name__ == "__main__":
    unittest.main()
