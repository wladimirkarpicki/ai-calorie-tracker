"""Адаптер vision-провайдеров с цепочкой фолбэков (docs/15).

Порядок для MVP:
  nvidia/nemotron-3.5-super-vl:free (primary)
  dots-studio/dots-3-note-preview:free
  nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free

На проде список цепочки приходит из настроек; http-клиент
инъектируется (для тестов - заглушка). Ошибкой считается и ответ с
error в теле, и пустой content при статусе 200.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from typing import Callable, Protocol

from calsnap.core.digest import Digest, DigestError, parse_digest

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Боевая цепочка (проверено на реальном API 06.11.2026, docs/15):
# 1. gemini-2.5-flash-lite: 619 prompt tokens, 2.0 с, валидный дигест,
#    около $0,0003 за запрос - лучший баланс цены и латентности;
# 2. gpt-4o-mini: 25 846 prompt tokens (OpenAI дорого тарифицирует
#    картинки), 5.5 с, валидный дигест - дорогой фолбэк;
# 3. stealth/crouton-alpha: бесплатно, но политика обучения не
#    опубликована - последний запас, не для прода по умолчанию.
#
# Free reasoning-модели (nemotron-3.5-super-vl, dots-3, gemma-4) НЕ
# работают для структурированного JSON: тратят все токены на reasoning
# и отдают content: null при finish=length.
DEFAULT_CHAIN = (
    "google/gemini-2.5-flash-lite",
    "openai/gpt-4o-mini",
)

FREE_CHAIN = (
    "stealth/crouton-alpha",
)

MVP_FREE_CHAIN = DEFAULT_CHAIN


class HttpResponse(Protocol):
    status: int

    def json(self) -> dict: ...


class HttpClient(Protocol):
    def post(self, url: str, headers: dict, payload: dict,
             timeout: float) -> HttpResponse: ...


class VisionUnavailableError(RuntimeError):
    """Ни одна модель цепочки не ответила валидным дигестом."""

    def __init__(self, attempts: list[str]) -> None:
        super().__init__("no vision model in the chain answered")
        self.attempts = list(attempts)


@dataclass
class VisionResult:
    digest: Digest
    model: str
    raw: dict = field(default_factory=dict, repr=False)


def data_url(image_bytes: bytes, mime: str = "image/jpeg") -> str:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def build_payload(model: str, system_prompt: str, image_bytes: bytes,
                  user_hint: str = "", max_tokens: int = 800) -> dict:
    user_text = user_hint or "Оцени блюдо на фото и верни JSON."
    return {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": [
                {"type": "text", "text": user_text},
                {"type": "image_url",
                 "image_url": {"url": data_url(image_bytes)}},
            ]},
        ],
    }


def _extract_json_text(text: str) -> str | None:
    """Достаёт JSON из ответа модели: либо чистый JSON, либо
    markdown-блок ```json ... ``` (проверено на реальном API)."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        without_fence = cleaned.split("```", 2)[1] if cleaned.count("```") >= 2 else cleaned
        if without_fence.startswith("json"):
            without_fence = without_fence[4:]
        cleaned = without_fence.strip()
    if not cleaned.startswith("{"):
        return None
    return cleaned


def _extract_text(body: dict) -> tuple[str | None, bool]:
    """Возвращает (текст ответа, была ли техническая ошибка)."""
    if body.get("error"):
        return None, True
    choices = body.get("choices")
    if not choices:
        return None, True
    content = choices[0].get("message", {}).get("content")
    if not content or not str(content).strip():
        return None, True
    return str(content).strip(), False


def analyze_image(image_bytes: bytes, system_prompt: str,
                  client: HttpClient, api_key: str,
                  chain: tuple[str, ...] = MVP_FREE_CHAIN,
                  user_hint: str = "") -> VisionResult:
    attempts: list[str] = []
    last_error: str | None = None
    for model in chain:
        attempts.append(model)
        response = client.post(
            OPENROUTER_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            payload=build_payload(model, system_prompt, image_bytes, user_hint),
            timeout=60.0,
        )
        if response.status >= 400:
            last_error = f"http {response.status}"
            continue
        body = response.json()
        text, tech_error = _extract_text(body)
        if tech_error or text is None:
            last_error = "upstream error or empty body"
            continue
        json_text = _extract_json_text(text)
        if json_text is None:
            last_error = "no json in content"
            continue
        try:
            payload = json.loads(json_text)
        except json.JSONDecodeError:
            last_error = "invalid json"
            continue
        try:
            digest = parse_digest(payload)
        except DigestError as exc:
            last_error = exc.code
            continue
        return VisionResult(digest=digest, model=model, raw=payload)
    raise VisionUnavailableError([f"{m}: {last_error}" for m in attempts])
