"""Tier 2 cached local OCR backed by RapidOCR ONNX Runtime."""
from __future__ import annotations
import hashlib
from pathlib import Path
from src.cache import DiskCache, cache_key, metrics
from .result import MediaAnalysis

class OcrService:
    def __init__(self, cache: DiskCache, *, model_version: str = "rapidocr-onnxruntime-1.2.3", prompt_version: str = "ocr-v1") -> None:
        self.cache, self.model_version, self.prompt_version = cache, model_version, prompt_version
        self._engine = None

    def analyze(self, image_path: str | Path) -> MediaAnalysis:
        path = Path(image_path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        key = cache_key({"input_hash": digest, "model_version": self.model_version, "prompt_version": self.prompt_version}, namespace="tier2:ocr", version=self.cache.version)
        cached = self.cache.get(key)
        if cached is not None:
            metrics.record("ocr", hit=True)
            return MediaAnalysis.from_cache(cached)
        try:
            from rapidocr_onnxruntime import RapidOCR
            self._engine = self._engine or RapidOCR()
            result, _ = self._engine(str(path))
            text = "\n".join(item[1] for item in (result or [])).strip()
            confidences = [float(item[2]) for item in (result or []) if len(item) > 2]
            analysis = MediaAnalysis(text or None, sum(confidences) / len(confidences) if confidences else (0.0 if not text else 0.6), "ok" if text else "empty")
        except ImportError:
            analysis = MediaAnalysis(None, None, "unavailable", "OCR_ENGINE_UNAVAILABLE")
        except Exception:
            analysis = MediaAnalysis(None, None, "failed", "OCR_FAILED")
        metrics.record("ocr", hit=False)
        self.cache.set(key, analysis.to_cache())
        return analysis
