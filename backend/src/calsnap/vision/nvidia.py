"""Vision-провайдер NVIDIA NIM (build.nvidia.com).

ВАЖНО (docs/15, раздел 4.1):

- в каталоге 84 модели, vision есть; фактически валидный дигест
  отдаёт `meta/llama-3.2-90b-vision-instruct`;
- API Catalog Terms: free tier только для exploration, testing and
  evaluation, продакшен запрещён. Поэтому этот провайдер в боте -
  только как аварийный фолбэк для тестового стенда, не боевой;
- из РФ и РБ ключ не получить (SMS-верификация), но выданный ключ
  работает.

Замер 06.11.2026: 58,9 с отклик (медленный), валидный дигест по
нашей схеме.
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

NIM_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_MODEL = "meta/llama-3.2-90b-vision-instruct"


class NvidiaVisionError(RuntimeError):
    pass


@dataclass(frozen=True)
class NvidiaResult:
    digest: Digest
    model: str
    latency: float


def load_key() -> str:
    key = os.getenv("NVIDIA_API_KEY", "")
    if not key:
        env = os.getenv("ENV_FILE", "")
        for path in [p for p in [env, str(_project_root() / ".env")] if p]:
            try:
                if os.path.exists(path):
                    for line in open(path, encoding="utf-8-sig").read().splitlines():
                        if line.startswith("NVIDIA_API_KEY="):
                            return line.split("=", 1)[1].strip()
            except OSError:
                pass
    return key


def _project_root():
    from pathlib import Path

    return Path(__file__).resolve().parents[4]


class NvidiaVisionClient:
    def __init__(self, api_key: str = "",
                 model: str = DEFAULT_MODEL) -> None:
        self.api_key = api_key or load_key()
        self.model = model

    def analyze(self, image_bytes: bytes, system_prompt: str,
                user_text: str = "Оцени блюдо на фото",
                timeout: float = 180.0) -> NvidiaResult:
        if not self.api_key:
            raise NvidiaVisionError("NVIDIA_API_KEY is not configured")
        payload = {
            "model": self.model,
            "max_tokens": 700,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url",
                     "image_url": {
                         "url": "data:image/jpeg;base64,"
                                + base64.b64encode(image_bytes).decode("ascii")}},
                ]},
            ],
        }
        req = urlrequest.Request(
            NIM_URL, data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json",
                     "Accept": "application/json"},
            method="POST")
        started = time.perf_counter()
        try:
            with urlrequest.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urlerror.HTTPError as exc:
            raise NvidiaVisionError(f"nvidia http {exc.code}") from exc
        except Exception as exc:
            raise NvidiaVisionError(f"nvidia failed: {exc}") from exc
        latency = time.perf_counter() - started
        choices = body.get("choices") or []
        content = choices[0].get("message", {}).get("content") if choices else None
        json_text = _extract_json_text(str(content or ""))
        if not json_text:
            raise NvidiaVisionError("no json in nvidia response")
        try:
            digest = parse_digest(json.loads(json_text))
        except DigestError as exc:
            raise NvidiaVisionError(f"invalid digest: {exc}") from exc
        return NvidiaResult(digest=digest, model=self.model, latency=latency)
