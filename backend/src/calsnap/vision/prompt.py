"""Загрузка системных промптов для vision-модели."""

from __future__ import annotations

from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[3] / "prompts"
DEFAULT_PROMPT = "food_photo_v1_ru.md"


def load_system_prompt(lang: str = "ru") -> str:
    name = DEFAULT_PROMPT if lang != "en" else "food_photo_v1_en.md"
    path = PROMPTS_DIR / name
    text = path.read_text(encoding="utf-8")
    return text.split("[SYSTEM]", 1)[1].split("[SCHEMA]", 1)[0].strip()


def load_examples(lang: str = "ru") -> str:
    name = DEFAULT_PROMPT if lang != "en" else "food_photo_v1_en.md"
    path = PROMPTS_DIR / name
    text = path.read_text(encoding="utf-8")
    return text.split("[EXAMPLES]", 1)[1].strip() if "[EXAMPLES]" in text else ""
