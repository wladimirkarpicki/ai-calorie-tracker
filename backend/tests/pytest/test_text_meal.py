"""Тесты текстового разбора еды (цепочка с заглушённым клиентом)."""

from __future__ import annotations

import json

import pytest

from calsnap.core.digest import DigestError
from calsnap.vision.chain import MVP_FREE_CHAIN, VisionUnavailableError
from calsnap.vision.text import parse_text_meal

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


class FakeResponse:
    def __init__(self, status=200, body=None):
        self.status = status
        self._body = body or {}

    def json(self):
        return self._body


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, headers, payload, timeout):
        self.calls.append(payload["messages"][1]["content"])
        return self.responses.pop(0)


def text_response(text):
    return FakeResponse(200, {"choices": [{"message": {"content": text}}]})


def test_text_parse_ok():
    client = FakeClient([text_response(json.dumps(GOOD_JSON,
                                                  ensure_ascii=False))])
    digest = parse_text_meal("вчера съел плов и салат", "ru",
                             client=client, api_key="k")
    assert digest.dish == "плов и салат"
    assert len(digest.items) == 2
    # текст ушёл в модель как user-сообщение
    assert "плов" in client.calls[0]


def test_text_empty_rejected():
    with pytest.raises(DigestError):
        parse_text_meal("   ", "ru", client=FakeClient([]), api_key="k")


def test_text_chain_fallback():
    """Одна модель в цепочке: ответ без JSON -> ошибка без падения."""
    from calsnap.vision.chain import MVP_FREE_CHAIN

    client = FakeClient([
        text_response("not a json"),
    ])
    try:
        parse_text_meal("омлет", "ru",
                        chain=(MVP_FREE_CHAIN[0],), client=client, api_key="k")
        raise AssertionError("expected VisionUnavailableError")
    except VisionUnavailableError:
        pass


def test_text_english_system():
    client = FakeClient([text_response(json.dumps(GOOD_JSON))])
    parse_text_meal("I ate pilaf and salad", "en", client=client, api_key="k")
    assert len(client.calls) == 1
