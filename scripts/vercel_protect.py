"""Отключение защиты деплоя Vercel (Vercel Authentication)."""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def get_token() -> str:
    import os

    key = os.getenv("VERCEL_TOKEN", "")
    if not key:
        env = ROOT / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8-sig").splitlines():
                if line.startswith("VERCEL_TOKEN="):
                    return line.split("=", 1)[1].strip()
    return key


def api(method: str, url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data,
        headers={"Authorization": f"Bearer {get_token()}",
                 "Content-Type": "application/json"},
        method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def main() -> int:
    project = api("GET", "https://api.vercel.com/v9/projects/landing")
    pid = project["id"]
    print("project:", pid)
    print("ssoProtection:", project.get("ssoProtection"))
    try:
        result = api("PATCH", f"https://api.vercel.com/v9/projects/{pid}",
                     {"ssoProtection": None})
        print("patched -> ssoProtection:", result.get("ssoProtection"))
    except Exception as exc:
        print("patch failed:", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
