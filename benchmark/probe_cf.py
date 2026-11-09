"""Боевая проверка vision-фолбэка Cloudflare Workers AI (BLK-1).

Прогон цепочки ПРОПУСКАЯ Google: только Cloudflare, на реальном фото.
Проверяет именно независимый контур (сеть, ключ, модель, валидность
дигеста), а не Google. Запуск:

    python benchmark/probe_cf.py path/to/food.jpg

Требует в окружении CF_API_TOKEN и CF_ACCOUNT_ID (токен read-only
достаточно: инференс Workers AI работает на Workers AI Read).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend" / "src"))

from calsnap.core.digest import Digest  # noqa: E402
from calsnap.vision.cloudflare import (  # noqa: E402
    CloudflareVisionClient,
    CloudflareVisionError,
)
from calsnap.vision.prompt import load_system_prompt  # noqa: E402


def load_env(name: str) -> str:
    """Ключ из окружения или .env (как в остальных probe-скриптах)."""
    value = os.getenv(name, "")
    if value:
        return value
    env_file = HERE.parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip()
    return ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("photo")
    parser.add_argument("--lang", default="ru", choices=("ru", "en"))
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()

    photo = Path(args.photo)
    if not photo.exists():
        print(f"ERROR: no file {photo}")
        return 2
    token = load_env("CF_API_TOKEN")
    account_id = load_env("CF_ACCOUNT_ID")
    if not (token and account_id):
        print("CF_API_TOKEN/CF_ACCOUNT_ID not found (env or .env)")
        return 2
    image_bytes = photo.read_bytes()
    system_prompt = load_system_prompt(args.lang)
    client = CloudflareVisionClient(token=token, account_id=account_id)

    ok = 0
    for run in range(1, args.runs + 1):
        label = f"run{run}"
        try:
            result = client.analyze(image_bytes, system_prompt)
        except CloudflareVisionError as exc:
            print(f"{label}: FAIL {exc}")
            continue
        digest: Digest = result.digest
        print(f"{label}: OK model={result.model} latency={result.latency:.2f}s")
        print(f"  dish={digest.dish!r} grams={digest.total_grams} "
              f"items={len(digest.items)}")
        for item in digest.items:
            print(f"   - {item.name} {item.grams} g")
        ok += 1
    print(f"valid: {ok}/{args.runs}")
    return 0 if ok == args.runs else 1


if __name__ == "__main__":
    raise SystemExit(main())
