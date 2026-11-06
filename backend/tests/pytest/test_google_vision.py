"""Тесты Google vision-провайдера: разбор ответа, ошибки, ключ."""

from __future__ import annotations

import json

import pytest

from calsnap.core.digest import DigestError
from calsnap.vision.google import GoogleVisionClient, GoogleVisionError

GOOD_JSON = {
    "dish": "Плов с курицей",
    "total_grams": 320,
    "confidence": 0.72,
    "items": [
        {"name": "рис отварной", "grams": 180, "confidence": 0.8},
        {"name": "курица", "grams": 90, "confidence": 0.7},
    ],
    "alcohol_grams": 0,
    "range_pct": 15,
    "portion_note": "тарелка 24 см",
}


def google_response(text: str) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def make_client(handler) -> GoogleVisionClient:
    return GoogleVisionClient(api_key="test-key",
                              http_post=handler)


def handler_text(text: str):
    def _post(url: str, payload: dict, timeout: float) -> dict:
        return google_response(text)

    return _post


def test_analyze_ok():
    client = make_client(handler_text(json.dumps(GOOD_JSON)))
    result = client.analyze(b"fake-image", "system prompt")
    assert result.model == "gemini-3.5-flash-lite"
    assert result.digest.dish == "Плов с курицей"
    assert result.latency >= 0


def test_analyze_markdown_fence():
    client = make_client(handler_text("```json\n" + json.dumps(GOOD_JSON) + "\n```"))
    result = client.analyze(b"img", "sys")
    assert result.digest.dish == "Плов с курицей"


def test_analyze_empty_response():
    client = make_client(handler_text(""))
    with pytest.raises(GoogleVisionError):
        client.analyze(b"img", "sys")


def test_analyze_no_json():
    client = make_client(handler_text("какой-то текст без json"))
    with pytest.raises(GoogleVisionError):
        client.analyze(b"img", "sys")


def test_analyze_invalid_digest():
    client = make_client(handler_text(json.dumps({"dish": "нет веса"})))
    with pytest.raises(GoogleVisionError):
        client.analyze(b"img", "sys")


def test_analyze_http_error():
    def boom(url, payload, timeout):
        raise OSError("503 service unavailable")

    client = make_client(boom)
    with pytest.raises(GoogleVisionError):
        client.analyze(b"img", "sys")


def test_key_required():
    client = GoogleVisionClient(api_key="")
    with pytest.raises(GoogleVisionError):
        client.analyze(b"img", "sys")


def test_payload_shape():
    seen = {}

    def capture(url, payload, timeout):
        seen.update({"url": url, "payload": payload})
        return google_response(json.dumps(GOOD_JSON))

    client = make_client(capture)
    client.analyze(b"img", "system prompt", user_text="плов")
    assert "gemini-3.5-flash-lite" in seen["url"]
    gen = seen["payload"]["generationConfig"]
    assert gen["responseMimeType"] == "application/json"
    parts = seen["payload"]["contents"][0]["parts"]
    assert parts[0]["text"] == "плов"
    assert parts[1]["inline_data"]["mime_type"] == "image/jpeg"
