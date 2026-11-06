"""HTTP-клиент OpenRouter на stdlib (urllib), без внешних зависимостей.

Реализует протокол HttpClient из vision.chain: post(url, headers,
payload, timeout) -> объект с .status и .json().
"""

from __future__ import annotations

import json
from urllib import error as urlerror
from urllib import request as urlrequest


class HttpResponse:
    def __init__(self, status: int, body: dict) -> None:
        self.status = status
        self._body = body

    def json(self) -> dict:
        return self._body


class UrllibClient:
    def post(self, url: str, headers: dict, payload: dict,
             timeout: float = 60.0) -> HttpResponse:
        body = json.dumps(payload).encode("utf-8")
        req = urlrequest.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with urlrequest.urlopen(req, timeout=timeout) as resp:
                return HttpResponse(resp.status,
                                    json.loads(resp.read().decode("utf-8")))
        except urlerror.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {"error": {"message": raw[:200]}}
            return HttpResponse(exc.code, parsed)


def default_client() -> UrllibClient:
    return UrllibClient()
