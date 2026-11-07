"""Проверка последних деплоев Vercel: статус и причина блокировки."""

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
    print("project:", pid, "sso:", project.get("ssoProtection"))
    deployments = api("GET",
                      f"https://api.vercel.com/v6/deployments?projectId={pid}&limit=5")
    for d in deployments.get("deployments", []):
        print(f"- {d.get('url')} state={d.get('readyState')} "
              f"created={d.get('created')}")
        if d.get("readyState") not in ("READY",):
            print("   error:", (d.get("errorMessage") or "")[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
