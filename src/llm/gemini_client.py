"""Gemini API client for Flash and Flash Lite agents."""
from __future__ import annotations

import os
from typing import Any

from google import genai
from google.genai import types


class GeminiClient:
    """Thin wrapper around the Google Gen AI SDK."""

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
        self._client: genai.Client | None = None

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    def _ensure_client(self) -> genai.Client:
        if not self._api_key:
            raise RuntimeError("GEMINI_API_KEY is not set; add it to your .env file.")
        if self._client is None:
            self._client = genai.Client(api_key=self._api_key)
        return self._client

    def generate(
        self,
        model: str,
        contents: str,
        *,
        system_instruction: str | None = None,
        response_mime_type: str | None = None,
        temperature: float | None = None,
    ) -> str:
        config_kwargs: dict[str, Any] = {}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if response_mime_type:
            config_kwargs["response_mime_type"] = response_mime_type
        if temperature is not None:
            config_kwargs["temperature"] = temperature
        config = types.GenerateContentConfig(**config_kwargs) if config_kwargs else None
        response = self._ensure_client().models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )
        text = response.text
        if not text:
            raise RuntimeError(f"Gemini returned empty text for model {model}")
        return text.strip()
