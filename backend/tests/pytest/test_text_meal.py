"""Тесты текстового разбора еды (Google-клиент с фейковым http_post).

10.11.2026: текстовый путь жил на OpenRouter-цепочке и падал на 401 -
"Could not parse the text" (фото-путь был переведён на Google, текстовый
забыли). Теперь тот же Google-клиент и порядок моделей, что у фото.
"""

from __future__ import annotations

import json

import pytest

from calsnap.core.digest import DigestError
from calsnap.vision.chain import MVP_FREE_CHAIN, VisionUnavailableError
from calsnap.vision.text import TEXT_SYSTEM_EN, TEXT_SYSTEM_RU, parse_text_meal

GOOD_JSON = {
    "dish": "плов и салат",
    "total_grams": 570,
    "confidence": 0.6,
    "items": [
        {"name": "плов с курицей", "grams": 320, "confidence": 0.6},
        {"name": "салат из овощей", "grams": 250, "confidence": 0.6},
    ],
    "alcohol_grams": 0,
    "range_pct": 25,
    "portion_note": "стандартные порции по описанию",
}


def google_response(text: str) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def make_post(responses):
    calls = []

    def _post(url, payload, timeout):
        calls.append({"url": url, "payload": payload})
        return responses.pop(0) if responses else google_response("")

    _post.calls = calls
    return _post


async def test_text_parse_ok():
    post = make_post([google_response(json.dumps(GOOD_JSON,
                                                 ensure_ascii=False))])
    digest = await parse_text_meal("вчера съел плов и салат", "ru",
                                   http_post=post, api_key="k")
    assert digest.dish == "плов и салат"
    assert len(digest.items) == 2
    # текст ушёл в модель как user-сообщение; системный промпт RU
    payload = post.calls[0]["payload"]
    assert "плов" in payload["contents"][0]["parts"][0]["text"]
    assert payload["system_instruction"]["parts"][0]["text"].startswith(TEXT_SYSTEM_RU)


async def test_text_empty_rejected():
    with pytest.raises(DigestError):
        await parse_text_meal("   ", "ru", http_post=make_post([]),
                              api_key="k")


async def test_text_english_system():
    post = make_post([google_response(json.dumps(GOOD_JSON))])
    digest = await parse_text_meal("I ate pilaf and salad", "en",
                                   http_post=post, api_key="k")
    assert digest.dish == "плов и салат"
    system = post.calls[0]["payload"]["system_instruction"]["parts"][0]["text"]
    assert system.startswith(TEXT_SYSTEM_EN)


async def test_text_no_json_raises_unavailable():
    post = make_post([google_response("not a json"),
                      google_response("not a json"),
                      google_response("not a json"),
                      google_response("not a json")])
    with pytest.raises(VisionUnavailableError):
        await parse_text_meal("омлет", "ru",
                              models=(("gemini-3.5-flash-lite", 2),
                                      ("gemini-3.8-flash", 2)),
                              http_post=post, api_key="k")
    assert len(post.calls) == 4          # вся цепочка отработала


async def test_text_first_model_wins():
    post = make_post([google_response("not a json"),
                      google_response(json.dumps(GOOD_JSON))])
    digest = await parse_text_meal("плов", "ru",
                                   models=(("gemini-3.5-flash-lite", 2),),
                                   http_post=post, api_key="k")
    assert digest.dish == "плов и салат"   # вторая попытка удалась
    assert len(post.calls) == 2


def test_default_models_match_worker_chain():
    from calsnap.vision.text import DEFAULT_MODELS

    assert DEFAULT_MODELS[0] == ("gemini-3.5-flash-lite", 4)
    assert MVP_FREE_CHAIN  # старый контур остался импортируемым
