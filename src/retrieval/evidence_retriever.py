"""Two-stage historical evidence retrieval."""
from __future__ import annotations
from dataclasses import dataclass
from src.ingestion.joins import DatasetJoins
from src.state.schemas import RawMessage
from .ranking import deterministic_candidates
from .similarity import jaccard_similarity


@dataclass(frozen=True)
class RetrievalResult:
    evidence_message_ids: list[str]
    evidence: list[dict[str, str]]
    stage_used: str


class EvidenceRetriever:
    def __init__(self, joins: DatasetJoins, *, stage1_min_results: int = 2, max_results: int = 5, semantic_min_similarity: float = 0.15) -> None:
        self.joins = joins
        self.stage1_min_results = stage1_min_results
        self.max_results = max_results
        self.semantic_min_similarity = semantic_min_similarity

    def retrieve(self, message: RawMessage) -> RetrievalResult:
        history = self.joins.history_by_user.get(message.user_id, [])
        stage1 = deterministic_candidates(message, history)[:self.max_results]
        if len(stage1) >= self.stage1_min_results:
            return self._result(stage1, "deterministic")
        seen = {row.get("message_id") for row in stage1}
        scored = [(jaccard_similarity(message.message_text, row.get("message_text", "")), row) for row in history if row.get("message_id") not in seen and row.get("message_id") != message.message_id]
        semantic = [row for score, row in sorted(scored, key=lambda item: item[0], reverse=True) if score >= self.semantic_min_similarity]
        selected = (stage1 + semantic)[:self.max_results]
        return self._result(selected, "semantic" if semantic else "deterministic")

    def _result(self, evidence: list[dict[str, str]], stage_used: str) -> RetrievalResult:
        normalized = [dict(row, events=self.joins.events_by_message_id.get(row.get("message_id", ""), [])) for row in evidence]
        return RetrievalResult(evidence_message_ids=[row["message_id"] for row in normalized], evidence=normalized, stage_used=stage_used)
