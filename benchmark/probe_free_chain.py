"""Прогон кандидатов free-vision с увеличенным max_tokens.

Цель: понять, какие модели реально отдают JSON-дигест, а какие
съедают токены на reasoning. Результат зафиксировать в
MVP_FREE_CHAIN (docs/15).
"""

from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path
from urllib import request as urlrequest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend" / "src"))

from calsnap.core.digest import parse_digest  # noqa: E402
from calsnap.vision.prompt import load_system_prompt  # noqa: E402

CANDIDATES = [
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "dots-studio/dots-3-note-preview:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "stealth/crouton-alpha",
]


def load_api_key() -> str:
    import os

    key = os.getenv("OPENROUTER_API_KEY", "")
    if not key:
        env = HERE.parent / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                if line.startswith("OPENROUTER_API_KEY="):
                    return line.split("=", 1)[1].strip()
    return key


def fixture() -> bytes:
    from io import BytesIO

    from PIL import Image, ImageDraw

    fixtures = HERE / "fixtures"
    images = sorted(fixtures.glob("*.jpg")) + sorted(fixtures.glob("*.jpeg"))
    if images:
        return images[0].read_bytes()
    img = Image.new("RGB", (900, 700), (245, 240, 235))
    draw = ImageDraw.Draw(img)
    draw.ellipse([80, 60, 820, 640], fill=(255, 255, 255),
                 outline=(200, 200, 200), width=4)
    draw.ellipse([200, 150, 470, 420], fill=(214, 168, 90))
    draw.ellipse([460, 260, 700, 470], fill=(150, 110, 70))
    draw.ellipse([260, 400, 520, 580], fill=(110, 150, 80))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def probe(model: str, image_b64: str, prompt: str, key: str,
          max_tokens: int) -> dict:
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": [
                {"type": "text", "text": "Оцени блюдо на фото"},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
            ]},
        ],
    }
    req = urlrequest.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urlrequest.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"model": model, "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "latency": round(time.perf_counter() - started, 1)}
    latency = round(time.perf_counter() - started, 1)
    choices = body.get("choices") or []
    message = choices[0].get("message", {}) if choices else {}
    content = message.get("content")
    reasoning = message.get("reasoning")
    finish = choices[0].get("finish_reason") if choices else None
    digest_ok = False
    if content:
        try:
            parse_digest(json.loads(content))
            digest_ok = True
        except Exception:
            digest_ok = False
    return {"model": model, "ok": True, "latency": latency,
            "finish": finish, "content_len": len(content or ""),
            "has_reasoning": bool(reasoning), "digest_ok": digest_ok,
            "content_head": (content or "")[:120].replace("\n", " ")}


def main() -> int:
    key = load_api_key()
    if not key:
        print("нет ключа")
        return 2
    image = fixture()
    image_b64 = base64.b64encode(image).decode("ascii")
    prompt = load_system_prompt("ru")
    print(f"max_tokens=900, fixture {len(image) / 1024:.0f} КБ\n")
    results = []
    for model in CANDIDATES:
        result = probe(model, image_b64, prompt, key, max_tokens=900)
        results.append(result)
        mark = "DIGEST" if result.get("digest_ok") else \
            ("HTTP-ERR" if not result.get("ok") else "no-digest")
        print(f"[{mark:8}] {model}: {result.get('latency')}s, "
              f"finish={result.get('finish')}, "
              f"content={result.get('content_len', 0)}, "
              f"reasoning={result.get('has_reasoning')}")
        if result.get("content_head"):
            print(f"           {result['content_head']}")
        if result.get("error"):
            print(f"           {result['error']}")
    print("\nJSON:")
    print(json.dumps(results, ensure_ascii=False, indent=1)[:1500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
