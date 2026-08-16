"""Strict, stdlib-only CSV dataset loading for Phase 1."""
from __future__ import annotations
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from src.state.schemas import ConversationType, MediaType, RawMessage

MESSAGE_COLUMNS = ("message_id", "user_id", "conversation_type", "group_id", "business_id", "sender_user_id", "created_at", "message_text", "media_type", "media_id", "forwarded_count")
CONTEXT_FILES = ("users.csv", "groups.csv", "group_members.csv", "business_accounts.csv", "user_business_history.csv", "message_history.csv", "message_events.csv", "images.csv", "voice_notes.csv", "daily_notification_summary.csv")


def _empty_to_none(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _media_type(value: str | None) -> MediaType:
    value = (value or "").strip().lower()
    return MediaType(value or MediaType.NONE.value)


def _read_rows(path: Path, required: Iterable[str] = ()) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"required dataset file is missing: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or [])
        missing = set(required) - columns
        if missing:
            raise ValueError(f"{path.name} is missing columns: {', '.join(sorted(missing))}")
        return list(reader)


def load_messages(dataset_dir: Path) -> list[RawMessage]:
    rows = _read_rows(dataset_dir / "messages.csv", MESSAGE_COLUMNS)
    messages: list[RawMessage] = []
    seen: set[str] = set()
    for row in rows:
        message_id = (row["message_id"] or "").strip()
        if not message_id or message_id in seen:
            raise ValueError(f"messages.csv has missing or duplicate message_id: {message_id!r}")
        seen.add(message_id)
        try:
            messages.append(RawMessage(message_id=message_id, user_id=(row["user_id"] or "").strip(),
                conversation_type=ConversationType((row["conversation_type"] or "").strip().lower()),
                group_id=_empty_to_none(row["group_id"]), business_id=_empty_to_none(row["business_id"]),
                sender_user_id=_empty_to_none(row["sender_user_id"]), created_at=(row["created_at"] or "").strip(),
                message_text=row["message_text"] or "", media_type=_media_type(row["media_type"]),
                media_id=_empty_to_none(row["media_id"]), forwarded_count=int((row["forwarded_count"] or "0").strip() or 0)))
        except (ValueError, KeyError) as exc:
            raise ValueError(f"invalid message row {message_id!r}: {exc}") from exc
    return messages


@dataclass(frozen=True)
class DatasetBundle:
    messages: list[RawMessage]
    context_tables: dict[str, list[dict[str, str]]]


def load_dataset(dataset_dir: str | Path) -> DatasetBundle:
    root = Path(dataset_dir)
    context_tables = {name.removesuffix(".csv"): _read_rows(root / name) for name in CONTEXT_FILES}
    return DatasetBundle(messages=load_messages(root), context_tables=context_tables)
