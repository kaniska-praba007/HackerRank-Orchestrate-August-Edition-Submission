"""Fact-preserving indexes used by the Phase 2 context layer."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable
from src.ingestion.loaders import DatasetBundle


def _index(rows: Iterable[dict[str, str]], key: str) -> dict[str, dict[str, str]]:
    return {row[key]: row for row in rows if row.get(key)}


def _multi_index(rows: Iterable[dict[str, str]], key: str) -> dict[str, list[dict[str, str]]]:
    indexed: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row.get(key):
            indexed[row[key]].append(row)
    return dict(indexed)


@dataclass(frozen=True)
class DatasetJoins:
    users_by_id: dict[str, dict[str, str]]
    groups_by_id: dict[str, dict[str, str]]
    businesses_by_id: dict[str, dict[str, str]]
    memberships_by_user_group: dict[tuple[str, str], dict[str, str]]
    business_history_by_user_business: dict[tuple[str, str], dict[str, str]]
    events_by_message_id: dict[str, list[dict[str, str]]]
    notification_by_user: dict[str, list[dict[str, str]]]
    history_by_user: dict[str, list[dict[str, str]]]

    @classmethod
    def from_bundle(cls, bundle: DatasetBundle) -> "DatasetJoins":
        tables = bundle.context_tables
        memberships = {(row["user_id"], row["group_id"]): row for row in tables["group_members"] if row.get("user_id") and row.get("group_id")}
        business_history = {(row["user_id"], row["business_id"]): row for row in tables["user_business_history"] if row.get("user_id") and row.get("business_id")}
        return cls(users_by_id=_index(tables["users"], "user_id"), groups_by_id=_index(tables["groups"], "group_id"),
                   businesses_by_id=_index(tables["business_accounts"], "business_id"), memberships_by_user_group=memberships,
                   business_history_by_user_business=business_history, events_by_message_id=_multi_index(tables["message_events"], "message_id"),
                   notification_by_user=_multi_index(tables["daily_notification_summary"], "user_id"), history_by_user=_multi_index(tables["message_history"], "user_id"))
