"""Safe resolution of media IDs to files declared by the dataset."""
from __future__ import annotations
from pathlib import Path
from src.ingestion.loaders import DatasetBundle
from src.state.schemas import MediaType, RawMessage


class MediaLoader:
    def __init__(self, dataset_dir: str | Path, bundle: DatasetBundle) -> None:
        self.dataset_dir = Path(dataset_dir).resolve()
        self._images = {row["image_id"]: row["file_path"] for row in bundle.context_tables["images"] if row.get("image_id")}
        self._voices = {row["voice_note_id"]: row["file_path"] for row in bundle.context_tables["voice_notes"] if row.get("voice_note_id")}

    def resolve(self, message: RawMessage) -> Path | None:
        if not message.media_id or message.media_type is MediaType.NONE:
            return None
        declared = self._images.get(message.media_id) if message.media_type is MediaType.IMAGE else self._voices.get(message.media_id)
        if not declared:
            return None
        candidate = (self.dataset_dir / declared).resolve()
        if self.dataset_dir not in candidate.parents or not candidate.is_file():
            return None
        return candidate
