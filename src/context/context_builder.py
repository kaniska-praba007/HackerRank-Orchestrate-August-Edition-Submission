"""Builds the immutable, fact-only ContextPackage."""
from __future__ import annotations
from src.ingestion.joins import DatasetJoins
from src.retrieval import EvidenceRetriever
from src.state.schemas import ContextPackage, RawMessage


class ContextBuilder:
    def __init__(self, joins: DatasetJoins, retriever: EvidenceRetriever | None = None) -> None:
        self.joins = joins
        self.retriever = retriever or EvidenceRetriever(joins)

    def build(self, message: RawMessage) -> ContextPackage:
        evidence = self.retriever.retrieve(message)
        group = dict(self.joins.groups_by_id.get(message.group_id or "", {}))
        if message.group_id:
            group["membership"] = self.joins.memberships_by_user_group.get((message.user_id, message.group_id), {})
        business = dict(self.joins.businesses_by_id.get(message.business_id or "", {}))
        if message.business_id:
            business["relationship"] = self.joins.business_history_by_user_business.get((message.user_id, message.business_id), {})
        return ContextPackage(user=dict(self.joins.users_by_id.get(message.user_id, {})), group=group, business=business,
            notification={"daily_summaries": self.joins.notification_by_user.get(message.user_id, [])},
            history={"evidence_message_ids": evidence.evidence_message_ids, "evidence": evidence.evidence, "retrieval_stage": evidence.stage_used})
