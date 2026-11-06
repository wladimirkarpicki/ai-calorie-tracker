"""Разбор текстового описания еды ("вчера съел плов и салат") в дигест.

Используем ту же цепочку vision-моделей, но с текстовым промптом:
модель возвращает тот же JSON-дигест (docs/07), состав компонентов
она оценивает по описанию. Результат проходит ту же валидацию.
"""

from __future__ import annotations

from calsnap.core.digest import Digest, DigestError, parse_digest
from calsnap.vision.chain import HttpClient, MVP_FREE_CHAIN

TEXT_SYSTEM_RU = (
    "Ты нутрициолог-аналитик. Пользователь описывает еду текстом. "
    "Оцени состав блюд и типичные веса порций. Не выдумывай блюда, "
    "которых нет в тексте. Скрытые калории (масло, соусы, алкоголь) "
    "отдельными компонентами. Алкоголь в поле alcohol_grams. "
    "Отвечай ТОЛЬКО JSON по схеме: dish, total_grams, confidence, "
    "items[{{name, grams, confidence, hidden}}], alcohol_grams, "
    "range_pct, portion_note."
)

TEXT_SYSTEM_EN = (
    "You are a nutrition analysis assistant. The user describes food as "
    "text. Estimate the composition and typical portion weights. Do not "
    "invent dishes not present in the text. Hidden calories (oil, "
    "sauces, alcohol) as separate components. Alcohol goes to "
    "alcohol_grams. Reply with JSON only, same schema: dish, "
    "total_grams, confidence, items, alcohol_grams, range_pct, "
    "portion_note."
)


def parse_text_meal(text: str, lang: str = "ru",
                    chain: tuple[str, ...] = MVP_FREE_CHAIN,
                    client: HttpClient | None = None,
                    api_key: str = "") -> Digest:
    """Разбор текста в дигест. Бросает DigestError/VisionUnavailableError."""
    import json

    from calsnap.vision.chain import (
        OPENROUTER_URL,
        VisionUnavailableError,
    )

    if not text or not text.strip():
        raise DigestError("text_empty", "text must be non-empty")

    system = TEXT_SYSTEM_RU if lang != "en" else TEXT_SYSTEM_EN
    attempts: list[str] = []
    last_error = "empty"
    for model in chain:
        attempts.append(model)
        payload = {
            "model": model,
            "max_tokens": 800,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": text.strip()[:1000]},
            ],
        }
        response = client.post(
            OPENROUTER_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            payload=payload,
            timeout=60.0,
        )
        if response.status >= 400:
            last_error = f"http {response.status}"
            continue
        body = response.json()
        choices = body.get("choices") or []
        content = choices[0].get("message", {}).get("content") if choices else None
        if not content:
            last_error = "empty body"
            continue
        from calsnap.vision.chain import _extract_json_text

        json_text = _extract_json_text(str(content))
        if json_text is None:
            last_error = "no json in content"
            continue
        try:
            digest = parse_digest(json.loads(json_text))
            return digest
        except DigestError as exc:
            last_error = exc.code
            continue
    raise VisionUnavailableError([f"{m}: {last_error}" for m in attempts])
