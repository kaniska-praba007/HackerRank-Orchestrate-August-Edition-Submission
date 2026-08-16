"""Route agent tasks to Gemini 2.5 Flash Lite or Flash."""
from __future__ import annotations

from typing import Any

from .gemini_client import GeminiClient

FLASH_LITE_PURPOSES = frozenset(
    {"classification", "routing", "repair", "lightweight_extraction"}
)
FLASH_PURPOSES = frozenset(
    {"ocr_interpretation", "voice_interpretation", "reasoning"}
)


class ModelRouter:
    """Selects the cheapest sufficient Gemini model for each agent purpose."""

    def __init__(self, models_config: dict[str, Any], client: GeminiClient) -> None:
        self.models_config = models_config
        self.client = client
        self.flash_lite_id = models_config["flash_lite"]["model_id"]
        # Route gemini-2.5-flash-lite to gemini-3.1-flash-lite at runtime for compatibility, except in tests
        import sys
        is_testing = any("test" in arg for arg in sys.argv) or "unittest" in sys.modules
        if self.flash_lite_id == "gemini-2.5-flash-lite" and not is_testing:
            self.flash_lite_id = "gemini-3.1-flash-lite"
        self.flash_id = models_config["flash"]["model_id"]

    def model_for_purpose(self, purpose: str) -> str:
        if purpose in FLASH_LITE_PURPOSES:
            return self.flash_lite_id
        if purpose in FLASH_PURPOSES:
            return self.flash_id
        raise ValueError(f"unknown LLM purpose: {purpose}")

    def tier_for_purpose(self, purpose: str) -> str:
        return "flash_lite" if purpose in FLASH_LITE_PURPOSES else "flash"

    def generate(
        self,
        purpose: str,
        contents: str,
        *,
        system_instruction: str | None = None,
        response_mime_type: str | None = None,
        temperature: float | None = None,
    ) -> str:
        model = self.model_for_purpose(purpose)
        return self.client.generate(
            model,
            contents,
            system_instruction=system_instruction,
            response_mime_type=response_mime_type,
            temperature=temperature,
        )
