"""Веб-интерфейс: сквозной проход по демо-приложению (calsnap.api.demo).

Сеть и модели подменены: проверяется путь запроса до дневника.
"""

from __future__ import annotations

import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from calsnap.api import demo
from calsnap.core.barcode import BarcodeLookup
from calsnap.core.digest import parse_digest
from calsnap.vision.chain import VisionResult

DIGEST = parse_digest({
    "dish": "Plov", "total_grams": 300, "confidence": 0.8,
    "items": [{"name": "Plov", "grams": 300, "confidence": 0.8,
               "protein_g": 18, "fat_g": 20, "carbs_g": 60}],
})


def _client(tmp_path, monkeypatch, key=""):
    monkeypatch.delenv("GOOGLE_AI_STUDIO_KEY", raising=False)
    monkeypatch.setenv("GAISK", key)
    monkeypatch.setenv("ENV_FILE", str(tmp_path / "absent.env"))
    app = demo.build_demo_app(f"sqlite+aiosqlite:///{tmp_path / 'demo.db'}")
    return TestClient(app)


def _auth(client) -> dict:
    return {"X-Telegram-Init-Data": client.get("/api/demo/session").json()["init_data"]}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as test_client:
        yield test_client


def test_barcode_saves_product(client, monkeypatch):
    monkeypatch.setattr(BarcodeLookup, "_default_get", lambda self, url, headers: {
        "product": {"product_name": "Spread", "nutriments": {
            "energy-kcal_100g": 539, "proteins_100g": 6.3,
            "fat_100g": 30.9, "carbohydrates_100g": 57.5}}})
    head = _auth(client)
    before = client.get("/api/today", headers=head).json()["eaten"]
    response = client.post("/api/meals/barcode/save", headers=head,
                           json={"barcode": "3017620422003", "grams": 30})
    assert response.status_code == 200
    today = client.get("/api/today", headers=head).json()
    assert today["eaten"] - before == pytest.approx(162, abs=2)
    assert today["meals"][-1]["dish"] == "Spread"


@pytest.mark.parametrize("path,body", [
    ("/api/meals/barcode/save", {"barcode": "12", "grams": 30}),
    ("/api/profile", {"height_cm": 5}),
    ("/api/profile", {"sex": "x"}),
    ("/api/profile", {"weight_kg": "heavy"}),
], ids=["barcode", "height", "sex", "weight"])
def test_bad_input_is_400(client, path, body):
    assert client.post(path, headers=_auth(client), json=body).status_code == 400


def test_recognition_without_key_says_so(client):
    head = _auth(client)
    assert client.get("/api/features").json() == {"recognition": False}
    for path, body in (("/api/meals/text/save", {"text": "two eggs"}),
                       ("/api/meals/photo", {"image_b64": "aGk="})):
        response = client.post(path, headers=head, json=body)
        assert response.status_code == 503
        assert "GAISK" in response.json()["detail"]


def test_photo_and_text_reach_the_diary(tmp_path, monkeypatch):
    async def fake_photo(image_bytes, system_prompt, settings, http_client):
        return VisionResult(digest=DIGEST, model="fake")

    async def fake_text(**_kwargs):
        return DIGEST

    monkeypatch.setattr("calsnap.worker._analyze_with_fallback", fake_photo)
    monkeypatch.setattr("calsnap.vision.text.parse_text_meal", fake_text)
    picture = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(picture, format="PNG")
    with _client(tmp_path, monkeypatch, key="test-key") as client:
        head = _auth(client)
        count = len(client.get("/api/today", headers=head).json()["meals"])
        photo = client.post("/api/meals/photo", headers=head, json={
            "image_b64": base64.b64encode(picture.getvalue()).decode()})
        text = client.post("/api/meals/text/save", headers=head, json={"text": "plov"})
        assert (photo.status_code, text.status_code) == (200, 200)
        assert len(client.get("/api/today", headers=head).json()["meals"]) == count + 2
        csv = client.get("/api/export?fmt=csv", headers=head).text
        assert "18" in csv and "Plov" in csv


def test_delete_only_own_meal(client):
    head = _auth(client)
    meal = client.get("/api/today", headers=head).json()["meals"]
    if not meal:
        meal_id = client.get("/api/meals/recent", headers=head).json()["meals"][0]["meal_id"]
        client.post("/api/meals/repeat", headers=head, json={"meal_id": meal_id})
        meal = client.get("/api/today", headers=head).json()["meals"]
    left = client.delete(f"/api/meals/{meal[-1]['id']}", headers=head).json()["meals"]
    assert len(left) == len(meal) - 1
    assert client.delete("/api/meals/999999", headers=head).status_code == 200
    assert client.delete("/api/meals/1").status_code == 401


async def test_text_prompt_carries_the_field_names():
    """Ключи ответа модель берёт из промпта: без схемы текст не разбирается."""
    import json

    from calsnap.vision.text import parse_text_meal

    seen = []

    def post(url, payload, timeout):
        seen.append(payload["system_instruction"]["parts"][0]["text"])
        answer = {"dish": "Plov", "total_grams": 300, "confidence": 0.8,
                  "items": [{"name": "Plov", "grams": 300, "confidence": 0.8}]}
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]}

    for lang in ("en", "ru"):
        await parse_text_meal("plov", lang=lang, http_post=post, api_key="test-key")
    assert all('"grams"' in prompt and '"hidden"' in prompt for prompt in seen)
