"""Vision-провайдер Google AI Studio (free tier).

Факты (проверено 06.11.2026, ключ заказчика):

- gemini-3.5-flash-lite: 6.0 с, валидный дигест по нашей схеме,
  image input работает, ответ JSON с responseMimeType;
- gemini-3.8-flash: 503 (high demand), повтор при нагрузке;
- имена моделей обновились: 2.5 -> 3.5/3.8 (2.x отдают 404 новым
  пользователям).

Юридический нюанс: контент free-tier используется для улучшения
продуктов Google (условия AI Studio), поэтому для боевого режима
нужно решение заказщика о приватности фото еды (docs/15, docs/09).
Бесплатный тир даёт rate limits AI Studio.
"""

from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass
from urllib import error as urlerror
from urllib import request as urlrequest

from calsnap.core.digest import Digest, DigestError, parse_digest
from calsnap.vision.chain import _extract_json_text

GOOGLE_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


class GoogleVisionError(RuntimeError):
    pass


@dataclass(frozen=True)
class GoogleResult:
    digest: Digest
    model: str
    latency: float


# GAISK - основное имя; старое остаётся для уже настроенных стендов и CI.
KEY_ENV_NAMES = ("GAISK", "GOOGLE_AI_STUDIO_KEY")


def env_key() -> str:
    """Ключ Google AI Studio из окружения процесса."""
    return next((os.environ[n] for n in KEY_ENV_NAMES if os.environ.get(n)), "")


def load_key() -> str:
    key = env_key()
    if not key:
        env = os.getenv("ENV_FILE") or str(
            _project_root() / ".env")
        try:
            if os.path.exists(env):
                for line in open(env, encoding="utf-8").read().splitlines():
                    if line.startswith(tuple(f"{n}=" for n in KEY_ENV_NAMES)):
                        return line.split("=", 1)[1].strip()
        except OSError:
            pass
    return key


def _project_root():
    from pathlib import Path

    return Path(__file__).resolve().parents[4]


class GoogleVisionClient:
    """Клиент Google AI Studio: бесплатный vision для нашего дигеста."""

    def __init__(self, api_key: str = "", model: str = DEFAULT_MODEL,
                 http_post=None) -> None:
        self.api_key = api_key or load_key()
        self.model = model or os.getenv("GOOGLE_MODEL", DEFAULT_MODEL)
        self.http_post = http_post or self._default_post

    def _default_post(self, url: str, payload: dict, timeout: float) -> dict:
        req = urlrequest.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlrequest.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urlerror.HTTPError as exc:
            # причина отказа лежит в теле ответа; ключ (в URL) в текст не идёт
            try:
                reason = json.loads(exc.read().decode("utf-8"))["error"]["message"]
            except Exception:
                reason = exc.reason
            raise GoogleVisionError(f"HTTP Error {exc.code}: {reason}"[:300]) from None

    def analyze_text(self, user_text: str, system_prompt: str,
                     timeout: float = 30.0,
                     max_tokens: int = 2000) -> GoogleResult:
        """Текстовый разбор (без фото): тот же контракт дигеста."""
        if not self.api_key:
            raise GoogleVisionError("GAISK is not configured")
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{
                "role": "user",
                "parts": [{"text": user_text}],
            }],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
            },
        }
        url = f"{GOOGLE_BASE}/{self.model}:generateContent?key={self.api_key}"
        started = time.perf_counter()
        try:
            body = self.http_post(url, payload, timeout)
        except Exception as exc:
            raise GoogleVisionError(f"google api failed: {exc}") from exc
        latency = time.perf_counter() - started
        candidates = body.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        content = "".join(p.get("text", "") for p in parts)
        json_text = _extract_json_text(content) if content else None
        if not json_text:
            raise GoogleVisionError(
                f"no json in google response: {content[:200]!r}")
        try:
            digest = parse_digest(json.loads(json_text))
        except DigestError as exc:
            # Сырой ответ в ошибке: модель иногда уходит в object-detection
            # (массив box_2d/label) или объект без items - без сырого
            # фрагмента диагностика слепая (лог стенда 10.11.2026).
            raise GoogleVisionError(
                f"invalid digest: {exc}; raw: {content[:300]!r}") from exc
        return GoogleResult(digest=digest, model=self.model, latency=latency)

    def analyze(self, image_bytes: bytes, system_prompt: str,
                user_text: str = "Оцени блюдо на фото",
                timeout: float = 30.0,
                max_tokens: int = 2000) -> GoogleResult:
        if not self.api_key:
            raise GoogleVisionError("GAISK is not configured")
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{
                "role": "user",
                "parts": [
                    {"text": user_text},
                    {"inline_data": {
                        "mime_type": "image/jpeg",
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                    }},
                ],
            }],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
            },
        }
        url = f"{GOOGLE_BASE}/{self.model}:generateContent?key={self.api_key}"
        started = time.perf_counter()
        try:
            body = self.http_post(url, payload, timeout)
        except Exception as exc:
            raise GoogleVisionError(f"google api failed: {exc}") from exc
        latency = time.perf_counter() - started
        candidates = body.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        content = "".join(p.get("text", "") for p in parts)
        json_text = _extract_json_text(content) if content else None
        if not json_text:
            raise GoogleVisionError(
                f"no json in google response: {content[:200]!r}")
        try:
            digest = parse_digest(json.loads(json_text))
        except DigestError as exc:
            # Сырой ответ в ошибке: модель иногда уходит в object-detection
            # (массив box_2d/label) или объект без items - без сырого
            # фрагмента диагностика слепая (лог стенда 10.11.2026).
            raise GoogleVisionError(
                f"invalid digest: {exc}; raw: {content[:300]!r}") from exc
        return GoogleResult(digest=digest, model=self.model, latency=latency)
