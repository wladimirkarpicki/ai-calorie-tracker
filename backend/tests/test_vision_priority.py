"""Тест приоритета primary-модели в цепочке vision.

Проверяем: primary получает больше попыток, чем алиасы, и выдаёт
результат, когда transient-ошибки проходят.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import calsnap.vision.google as google_mod  # noqa: E402
import calsnap.worker as worker  # noqa: E402


class FakeResult:
    def __init__(self, model: str) -> None:
        self.digest = None
        self.model = model


def test_primary_has_priority():
    calls: list[str] = []
    fails = {"left": 2}          # общий счётчик: клиент создаётся заново

    class FakeClient:
        def __init__(self, api_key: str, model: str) -> None:
            self.model = model
            calls.append(model)

        def analyze(self, image_bytes, system_prompt):
            if fails["left"] > 0:
                fails["left"] -= 1
                raise google_mod.GoogleVisionError("503 transient")
            return FakeResult(self.model)

    original = google_mod.GoogleVisionClient
    google_mod.GoogleVisionClient = FakeClient
    settings = type("S", (), {
        "google_ai_studio_key": "k",
        "vision_provider": "google",
        "google_vision_model": "primary-model",
        "openrouter_api_key": "k",
        "vision_chain": ("primary-model",),
    })()
    try:
        result = asyncio.run(worker._analyze_with_fallback(
            b"img", "sys", settings, None))
    finally:
        google_mod.GoogleVisionClient = original

    assert result.model == "primary-model", result.model
    assert calls.count("primary-model") >= 3, calls
    print("OK primary priority, attempts:", len(calls))


if __name__ == "__main__":
    test_primary_has_priority()
