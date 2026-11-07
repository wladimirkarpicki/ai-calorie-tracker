"""Тесты NVIDIA vision-провайдера: разбор, формат payload, ошибки."""

from __future__ import annotations

import json

import pytest

import calsnap.vision.nvidia as nv
from calsnap.vision.nvidia import NvidiaVisionClient, NvidiaVisionError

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


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload
        self.status = 200

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def patch_urlopen(monkeypatch, payload: dict, captured: dict):
    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["payload"] = json.loads(req.data.decode("utf-8"))
        captured["headers"] = dict(req.header_items())
        captured["timeout"] = timeout
        return FakeResponse(payload)

    monkeypatch.setattr(nv.urlrequest, "urlopen", fake_urlopen)


def test_analyze_ok(monkeypatch):
    captured: dict = {}
    patch_urlopen(monkeypatch,
                  {"choices": [{"message": {"content":
                                            json.dumps(GOOD_JSON)}}]},
                  captured)
    client = NvidiaVisionClient(api_key="test-key", model="test/model")
    result = client.analyze(b"img", "system prompt")

    assert result.model == "test/model"
    assert result.digest.dish == "Плов с курицей"
    assert len(result.digest.items) == 2
    assert result.latency >= 0

    payload = captured["payload"]
    assert payload["model"] == "test/model"
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][0]["content"] == "system prompt"
    user_parts = payload["messages"][1]["content"]
    assert user_parts[0]["type"] == "text"
    assert user_parts[1]["type"] == "image_url"
    assert user_parts[1]["image_url"]["url"].startswith(
        "data:image/jpeg;base64,")
    assert captured["headers"].get("Authorization") == "Bearer test-key"


def test_analyze_rejects_non_json(monkeypatch):
    captured: dict = {}
    patch_urlopen(monkeypatch,
                  {"choices": [{"message": {"content": "нет json"}}]},
                  captured)
    client = NvidiaVisionClient(api_key="k", model="m")
    with pytest.raises(NvidiaVisionError):
        client.analyze(b"img", "sys")


def test_analyze_rejects_empty_choices(monkeypatch):
    captured: dict = {}
    patch_urlopen(monkeypatch, {"choices": []}, captured)
    client = NvidiaVisionClient(api_key="k", model="m")
    with pytest.raises(NvidiaVisionError):
        client.analyze(b"img", "sys")


def test_analyze_http_error(monkeypatch):
    def boom(req, timeout=None):
        from urllib import error

        raise error.HTTPError(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            429, "Too Many Requests", {}, None)

    monkeypatch.setattr(nv.urlrequest, "urlopen", boom)
    client = NvidiaVisionClient(api_key="k", model="m")
    with pytest.raises(NvidiaVisionError):
        client.analyze(b"img", "sys")


def test_key_required():
    client = NvidiaVisionClient(api_key="")
    with pytest.raises(NvidiaVisionError):
        client.analyze(b"img", "sys")
