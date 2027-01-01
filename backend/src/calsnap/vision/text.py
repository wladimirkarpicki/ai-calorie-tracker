"""Разбор текстового описания еды ("вчера съел плов и салат") в дигест.

Историческая ошибка (найдена 10.11.2026 на живом стенде): текстовый путь
ходил в OpenRouter-цепочку со старым ключом и падал на 401 - "Could not
parse the text". После миграции vision на Google фото-путь был переведен,
а текстовый забыли. Теперь используется тот же Google-клиент и тот же
порядок моделей с ретраями, что и фото (worker._analyze_with_fallback).
"""

from __future__ import annotations

from calsnap.core.digest import Digest, DigestError
from calsnap.vision.chain import VisionUnavailableError
from calsnap.vision.prompt import ENGLISH_ONLY, load_schema

TEXT_SYSTEM_RU = (
    "Ты нутрициолог-аналитик. Пользователь описывает еду текстом. "
    "Оцени состав блюд и типичные веса порций. Не выдумывай блюда, "
    "которых нет в тексте. Скрытые калории (масло, соусы, алкоголь) "
    "отдельными компонентами. Алкоголь в поле alcohol_grams. "
    "Отвечай ТОЛЬКО JSON-объектом по схеме: dish, total_grams, "
    "confidence, items, alcohol_grams, range_pct, portion_note. "
    "Без markdown-обёрток и без object-detection разметки."
)

TEXT_SYSTEM_EN = (
    "You are a nutrition analysis assistant. The user describes food as "
    "text. Estimate the composition and typical portion weights. Do not "
    "invent dishes not present in the text. Hidden calories (oil, "
    "sauces, alcohol) as separate components. Alcohol goes to "
    "alcohol_grams. Reply with a JSON OBJECT only, same schema: dish, "
    "total_grams, confidence, items, alcohol_grams, range_pct, "
    "portion_note. No markdown fences, no object-detection markup. "
    + ENGLISH_ONLY
)

# Тот же порядок, что в worker._analyze_with_fallback: primary-модель
# получает до 4 попыток с нарастающей паузой (free-тир периодически 503),
# алиасы - по одной.
DEFAULT_MODELS = (
    ("gemini-3.5-flash-lite", 4),
    ("gemini-flash-lite-latest", 1),
    ("gemini-3.8-flash", 1),
)


async def parse_text_meal(
        text: str,
        lang: str = "ru",
        models: tuple[tuple[str, int], ...] | None = None,
        http_post=None,
        api_key: str = "") -> Digest:
    """Разбор текста в дигест через Google AI Studio. Бросает
    DigestError (пустой текст) или VisionUnavailableError (цепочка)."""
    import asyncio

    from calsnap.vision.google import GoogleVisionClient, GoogleVisionError

    if not text or not text.strip():
        raise DigestError("text_empty", "text must be non-empty")

    from calsnap.vision.google import load_key

    key = api_key or load_key()
    # Без самой схемы модель придумывает имена полей (weight_g вместо
    # grams), и parse_digest отклоняет ответ.
    system = TEXT_SYSTEM_RU if lang != "en" else TEXT_SYSTEM_EN
    system = f"{system}\n\n{load_schema(lang)}"
    seen: list[str] = []
    last_error: Exception | None = None
    for model, attempts in (models or DEFAULT_MODELS):
        client = GoogleVisionClient(api_key=key, model=model,
                                    http_post=http_post)
        for attempt in range(1, attempts + 1):
            seen.append(f"{model}#{attempt}")
            try:
                result = client.analyze_text(text.strip()[:1000], system)
                return result.digest
            except GoogleVisionError as exc:
                last_error = exc
                if attempt < attempts:
                    await asyncio.sleep(min(2 ** attempt, 8))
                continue
    raise VisionUnavailableError([f"{m}: {last_error}" for m in seen])
