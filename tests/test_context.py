import unittest
from pathlib import Path
from src.context import ContextBuilder
from src.ingestion import load_dataset
from src.ingestion.joins import DatasetJoins
from src.retrieval import EvidenceRetriever

ROOT = Path(__file__).resolve().parents[1]

class ContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = load_dataset(ROOT / "dataset")
        cls.joins = DatasetJoins.from_bundle(cls.bundle)

    def test_context_is_fact_only_and_complete(self):
        context = ContextBuilder(self.joins).build(self.bundle.messages[0])
        self.assertEqual(set(context.__dict__), {"user", "group", "business", "notification", "history"})
        self.assertIn("evidence_message_ids", context.history)

    def test_retrieval_evidence_ids_exist_in_history(self):
        result = EvidenceRetriever(self.joins).retrieve(self.bundle.messages[0])
        history_ids = {row["message_id"] for rows in self.joins.history_by_user.values() for row in rows}
        self.assertTrue(set(result.evidence_message_ids) <= history_ids)
        self.assertIn(result.stage_used, {"deterministic", "semantic"})

if __name__ == "__main__":
    unittest.main()
