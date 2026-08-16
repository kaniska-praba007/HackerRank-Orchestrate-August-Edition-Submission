import json
import unittest

from src.config import load_config
from src.llm import (
    FLASH_LITE_PURPOSES,
    FLASH_PURPOSES,
    GeminiClient,
    ModelRouter,
    extract_json_block,
    parse_structured_output,
    with_retry,
)
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LlmDesignTests(unittest.TestCase):
    def test_models_config_targets_gemini_25_flash_variants(self):
        config = load_config(ROOT / "configs" / "models.yaml")
        self.assertEqual(config["flash_lite"]["model_id"], "gemini-2.5-flash-lite")
        self.assertEqual(config["flash"]["model_id"], "gemini-2.5-flash")
        self.assertEqual(set(config["flash_lite"]["purpose"]), set(FLASH_LITE_PURPOSES))
        self.assertEqual(set(config["flash"]["purpose"]), set(FLASH_PURPOSES))

    def test_model_router_selects_tier_by_purpose(self):
        config = load_config(ROOT / "configs" / "models.yaml")
        router = ModelRouter(config, GeminiClient(api_key="test-key"))
        self.assertEqual(router.model_for_purpose("classification"), "gemini-2.5-flash-lite")
        self.assertEqual(router.model_for_purpose("reasoning"), "gemini-2.5-flash")
        self.assertEqual(router.tier_for_purpose("repair"), "flash_lite")
        self.assertEqual(router.tier_for_purpose("ocr_interpretation"), "flash")

    def test_gemini_client_requires_api_key(self):
        client = GeminiClient(api_key="")
        self.assertFalse(client.configured)
        with self.assertRaises(RuntimeError):
            client.generate("gemini-2.5-flash-lite", "hello")

    def test_structured_output_parses_json(self):
        payload = parse_structured_output('{"action":"digest","confidence":0.5}')
        self.assertEqual(payload["action"], "digest")
        fenced = extract_json_block('Here is the result:\n```json\n{"ok": true}\n```')
        self.assertEqual(json.loads(fenced)["ok"], True)

    def test_with_retry_recovers_from_transient_errors(self):
        attempts = {"count": 0}

        def flaky() -> str:
            attempts["count"] += 1
            if attempts["count"] < 2:
                raise TimeoutError("temporary")
            return "ok"

        self.assertEqual(with_retry(flaky, max_attempts=3, delay_seconds=0), "ok")
        self.assertEqual(attempts["count"], 2)


if __name__ == "__main__":
    unittest.main()
