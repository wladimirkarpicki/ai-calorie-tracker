"""Проба Google AI Studio (free tier): vision для анализа еды.

Ключ: GOOGLE_AI_STUDIO_KEY в .env. Free tier голый: без кредитов,
лимиты RPM/RPD по тарифу. ВАЖНО: контент free-tier используется для
улучшения продуктов Google (docs/15) - вопрос приватности фото еды
решает заказщик.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
from pathlib import Path
from urllib import request as urlrequest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend" / "src"))

from calsnap.core.digest import parse_digest  # noqa: E402
from calsnap.vision.chain import _extract_json_text  # noqa: E402
from calsnap.vision.prompt import load_system_prompt  # noqa: E402

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def load_key() -> str:
    key = os.getenv("GOOGLE_AI_STUDIO_KEY", "")
    if not key:
        env = HERE.parent / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                if line.startswith("GOOGLE_AI_STUDIO_KEY="):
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


def probe(model: str, image: bytes, prompt: str, key: str) -> dict:
    payload = {
        "system_instruction": {"parts": [{"text": prompt}]},
        "contents": [{
            "role": "user",
            "parts": [
                {"text": "Оцени блюдо на фото"},
                {"inline_data": {"mime_type": "image/jpeg",
                                 "data": base64.b64encode(image).decode()}},
            ],
        }],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 800,
            "responseMimeType": "application/json",
        },
    }
    url = f"{BASE}/{model}:generateContent?key={key}"
    req = urlrequest.Request(url, data=json.dumps(payload).encode("utf-8"),
                             headers={"Content-Type": "application/json"},
                             method="POST")
    started = time.perf_counter()
    try:
        with urlrequest.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        detail = ""
        if hasattr(exc, "read"):
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        return {"model": model, "ok": False,
                "error": f"{type(exc).__name__}: {exc} {detail}",
                "latency": round(time.perf_counter() - started, 1)}
    latency = round(time.perf_counter() - started, 1)
    candidates = body.get("candidates") or []
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    content = "".join(p.get("text", "") for p in parts)
    usage = body.get("usageMetadata") or {}
    digest = None
    parse_error = ""
    json_text = _extract_json_text(content) if content else None
    if json_text:
        try:
            digest = parse_digest(json.loads(json_text))
        except Exception as exc:
            parse_error = f"{type(exc).__name__}: {exc}"
    elif content:
        parse_error = "no json extracted"
    return {"model": model, "ok": True, "latency": latency,
            "digest_ok": digest is not None,
            "parse_error": parse_error,
            "prompt_tokens": usage.get("promptTokens"),
            "completion_tokens": usage.get("candidatesTokenCount"),
            "dish": digest.dish if digest else None,
            "items": len(digest.items) if digest else 0,
            "content_head": content[:160].replace("\n", " ")}


def main() -> int:
    key = load_key()
    if not key:
        print("GOOGLE_AI_STUDIO_KEY не найден (.env)")
        return 2
    image = fixture()
    prompt = load_system_prompt("ru")
    print(f"Google AI Studio probe, fixture {len(image) / 1024:.0f} КБ\n")
    results = []
    for model in ("gemini-3.5-flash-lite", "gemini-3.8-flash",
                  "gemini-flash-lite-latest"):
        result = probe(model, image, prompt, key)
        results.append(result)
        mark = "DIGEST" if result.get("digest_ok") else \
            ("HTTP-ERR" if not result.get("ok") else "no-digest")
        print(f"[{mark:8}] {model}: {result.get('latency')}s, "
              f"pt={result.get('prompt_tokens')}, ct={result.get('completion_tokens')}")
        if result.get("dish"):
            print(f"           dish={result['dish']!r}, items={result['items']}")
        if result.get("parse_error"):
            print(f"           {result['parse_error']}")
        if result.get("content_head"):
            print(f"           {result['content_head']}")
        if result.get("error"):
            print(f"           {str(result['error'])[:300]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
