"""Vision-провайдер Cloudflare Workers AI (независимый фолбэк).

Факты (research 07.11.2026, docs/15):
- free-tier: 10 000 neurons/сутки (сброс 00:00 UTC), 300 rpm text-gen,
  720 rpm image-to-text; без карты;
- модель по умолчанию @cf/meta/llama-3.2-11b-vision-instruct
  (расчёт около 300 фото/сутки на free-tier);
- REST OpenAI-совместимый: POST /v1/chat/completions.

Включается env-флагом VISION_CF=1 + CF_API_TOKEN + CF_ACCOUNT_ID.
"""

from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass
from urllib import request as urlrequest

from calsnap.core.digest import Digest, DigestError, parse_digest
from calsnap.vision.chain import _extract_json_text

DEFAULT_MODEL = "@cf/meta/llama-3.2-11b-vision-instruct"


class CloudflareVisionError(RuntimeError):
    pass


@dataclass(frozen=True)
class CloudflareResult:
    digest: Digest
    model: str
    latency: float


def _url(account_id: str) -> str:
    return (f"https://api.cloudflare.com/client/v4/accounts/{account_id}"
            "/ai/v1/chat/completions")


class CloudflareVisionClient:
    def __init__(self, token: str = "", account_id: str = "",
                 model: str = DEFAULT_MODEL,
                 http_post=None) -> None:
        self.token = token or os.getenv("CF_API_TOKEN", "")
        self.account_id = account_id or os.getenv("CF_ACCOUNT_ID", "")
        self.model = model or os.getenv("CF_MODEL", DEFAULT_MODEL)
        self.http_post = http_post or self._default_post

    def _default_post(self, url: str, payload: dict, headers: dict,
                      timeout: float) -> dict:
        req = urlrequest.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers=headers, method="POST")
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def analyze(self, image_bytes: bytes, system_prompt: str,
                user_text: str = "Оцени блюдо на фото",
                timeout: float = 60.0) -> CloudflareResult:
        if not (self.token and self.account_id):
            raise CloudflareVisionError("CF_API_TOKEN/CF_ACCOUNT_ID not set")
        payload = {
            "model": self.model,
            "max_tokens": 900,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {
                        "url": "data:image/jpeg;base64,"
                               + base64.b64encode(image_bytes).decode("ascii")}},
                ]},
            ],
        }
        started = time.perf_counter()
        try:
            body = self.http_post(
                _url(self.account_id), payload,
                {"Authorization": f"Bearer {self.token}",
                 "Content-Type": "application/json"}, timeout)
        except Exception as exc:
            raise CloudflareVisionError(f"cf api failed: {exc}") from exc
        latency = time.perf_counter() - started
        choices = body.get("result", body).get("choices") or []
        content = choices[0].get("message", {}).get("content") if choices else None
        json_text = _extract_json_text(str(content or "")) if content else None
        if not json_text:
            raise CloudflareVisionError("no json in cf response")
        try:
            digest = parse_digest(json.loads(json_text))
        except DigestError as exc:
            raise CloudflareVisionError(f"invalid digest: {exc}") from exc
        return CloudflareResult(digest=digest, model=self.model,
                                latency=latency)
