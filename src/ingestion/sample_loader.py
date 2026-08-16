"""Load sample_messages.csv rows with expected labels for offline evaluation."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from src.ingestion.loaders import MESSAGE_COLUMNS, _empty_to_none, _media_type, _read_rows
from src.state.schemas import Action, ConversationType, MessageType, RawMessage


@dataclass(frozen=True)
class SampleExample:
    message: RawMessage
    expected_action: Action
    expected_message_type: MessageType
    expected_reason: str
    expected_confidence: float
    expected_evidence_message_ids: str


LABEL_COLUMNS = ("action", "message_type", "reason", "confidence", "evidence_message_ids")


def _parse_message(row: dict[str, str]) -> RawMessage:
    message_id = (row["message_id"] or "").strip()
    return RawMessage(
        message_id=message_id,
        user_id=(row["user_id"] or "").strip(),
        conversation_type=ConversationType((row["conversation_type"] or "").strip().lower()),
        group_id=_empty_to_none(row["group_id"]),
        business_id=_empty_to_none(row["business_id"]),
        sender_user_id=_empty_to_none(row["sender_user_id"]),
        created_at=(row["created_at"] or "").strip(),
        message_text=row["message_text"] or "",
        media_type=_media_type(row["media_type"]),
        media_id=_empty_to_none(row["media_id"]),
        forwarded_count=int((row["forwarded_count"] or "0").strip() or 0),
    )


def load_sample_examples(dataset_dir: str | Path) -> list[SampleExample]:
    path = Path(dataset_dir) / "sample_messages.csv"
    rows = _read_rows(path, (*MESSAGE_COLUMNS, *LABEL_COLUMNS))
    examples: list[SampleExample] = []
    seen: set[str] = set()
    for row in rows:
        message_id = (row["message_id"] or "").strip()
        if not message_id or message_id in seen:
            raise ValueError(f"sample_messages.csv has missing or duplicate message_id: {message_id!r}")
        seen.add(message_id)
        examples.append(
            SampleExample(
                message=_parse_message(row),
                expected_action=Action((row["action"] or "").strip().lower()),
                expected_message_type=MessageType((row["message_type"] or "").strip().lower()),
                expected_reason=(row["reason"] or "").strip(),
                expected_confidence=float((row["confidence"] or "0").strip()),
                expected_evidence_message_ids=(row["evidence_message_ids"] or "none").strip() or "none",
            )
        )
    return examples
