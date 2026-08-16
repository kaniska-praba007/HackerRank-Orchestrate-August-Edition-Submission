"""Tier 2 cached local transcription backed by faster-whisper."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
from src.cache import DiskCache, cache_key, metrics
from .result import MediaAnalysis

class TranscriptionService:
    def __init__(self, cache: DiskCache, *, model_version: str = "faster-whisper-tiny.en", prompt_version: str = "transcription-v1") -> None:
        self.cache, self.model_version, self.prompt_version = cache, model_version, prompt_version
        self._model = None

    def analyze(self, audio_path: str | Path) -> MediaAnalysis:
        path = Path(audio_path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        key = cache_key({"input_hash": digest, "model_version": self.model_version, "prompt_version": self.prompt_version}, namespace="tier2:transcription", version=self.cache.version)
        cached = self.cache.get(key)
        if cached is not None:
            metrics.record("transcription", hit=True)
            return MediaAnalysis.from_cache(cached)
        try:
            from faster_whisper import WhisperModel
            if self._model is None:
                name = os.environ.get("WHISPER_MODEL", "tiny.en")
                self._model = WhisperModel(name, device="cpu", compute_type="int8")
            segments, _ = self._model.transcribe(str(path), beam_size=1)
            text = " ".join(segment.text.strip() for segment in segments).strip()
            analysis = MediaAnalysis(text or None, 0.70 if text else 0.0, "ok" if text else "empty")
        except ImportError:
            analysis = MediaAnalysis(None, None, "unavailable", "TRANSCRIPTION_ENGINE_UNAVAILABLE")
        except Exception:
            analysis = MediaAnalysis(None, None, "failed", "TRANSCRIPTION_FAILED")
        metrics.record("transcription", hit=False)
        self.cache.set(key, analysis.to_cache())
        return analysis
