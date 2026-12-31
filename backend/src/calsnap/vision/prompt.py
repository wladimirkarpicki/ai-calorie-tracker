"""Загрузка системных промптов для vision-модели.

Системный промпт = раздел [SYSTEM] + раздел [SCHEMA]: без схемы модель
придумывает свой формат (проверено на реальном API, docs/15).
"""

from __future__ import annotations

from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[3] / "prompts"
DEFAULT_PROMPT = "food_photo_v1_ru.md"


def _prompt_file(lang: str = "ru") -> Path:
    name = DEFAULT_PROMPT if lang != "en" else "food_photo_v1_en.md"
    return PROMPTS_DIR / name


def load_schema(lang: str = "ru") -> str:
    """[SCHEMA]: имена полей, которых ждёт parse_digest."""
    text = _prompt_file(lang).read_text(encoding="utf-8")
    return text.split("[SCHEMA]", 1)[1].split("[EXAMPLES]", 1)[0].strip()


def load_system_prompt(lang: str = "ru") -> str:
    """[SYSTEM] + [SCHEMA]: полный контракт ответа для модели."""
    text = _prompt_file(lang).read_text(encoding="utf-8")
    head = text.split("[SCHEMA]", 1)[0].split("[SYSTEM]", 1)[1].strip()
    schema = text.split("[SCHEMA]", 1)[1].split("[EXAMPLES]", 1)[0].strip()
    return f"{head}\n\nСхема ответа:\n{schema}"


def load_examples(lang: str = "ru") -> str:
    text = _prompt_file(lang).read_text(encoding="utf-8")
    return text.split("[EXAMPLES]", 1)[1].strip() if "[EXAMPLES]" in text else ""
