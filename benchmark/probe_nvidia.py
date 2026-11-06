"""Проба vision-моделей NVIDIA NIM (build.nvidia.com).

Важно: по API Catalog Terms free tier NVIDIA - только для
"exploration, testing, and evaluation", продакшен запрещён.
Поэтому этот скрипт - benchmark-rail, не боевой (docs/15, 4.1).

Кандидаты (каталог 06.11.2026): nemotron-3.5-super-vl-120b-a12b,
nemotron-nano-3-30b-a3b, kimi-k2.6, glm-5.3-flash,
deepseek-v4.1-flash, phi-3-vision-128k-instruct, llama-3.2-90b-vision.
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
from calsnap.vision.chain import _extract_json_text  # noqa: E402
from calsnap.vision.prompt import load_system_prompt  # noqa: E402

NIM_BASE = "https://integrate.api.nvidia.com/v1/chat/completions"

CANDIDATES = [
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia/nemotron-nano-3-30b-a3b",
    "moonshotai/kimi-k2.6",
    "z-ai/glm-5.3-flash",
    "deepseek-ai/deepseek-v4.1-flash",
    "microsoft/phi-3-vision-128k-instruct",
    "meta/llama-3.2-90b-vision-instruct",
]


def load_key() -> str:
    import os

    key = os.getenv("NVIDIA_API_KEY", "")
    if not key:
        env = HERE.parent / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                if line.startswith("NVIDIA_API_KEY="):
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
          max_tokens: int = 700, temperature: float = 0.2) -> dict:
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": 0.9,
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
        NIM_BASE,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json",
                 "Accept": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urlrequest.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        detail = ""
        if hasattr(exc, "read"):
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        return {"model": model, "ok": False,
                "error": f"{type(exc).__name__}: {exc} {detail}",
                "latency": round(time.perf_counter() - started, 1)}
    latency = round(time.perf_counter() - started, 1)
    choices = body.get("choices") or []
    message = choices[0].get("message", {}) if choices else {}
    content = message.get("content") or ""
    usage = body.get("usage") or {}
    digest = None
    parse_error = ""
    json_text = _extract_json_text(content)
    if json_text:
        try:
            digest = parse_digest(json.loads(json_text))
        except Exception as exc:
            parse_error = f"{type(exc).__name__}: {exc}"
    elif content:
        parse_error = "no json extracted"
    return {"model": model, "ok": True, "latency": latency,
            "finish": choices[0].get("finish_reason") if choices else None,
            "digest_ok": digest is not None,
            "parse_error": parse_error,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "dish": digest.dish if digest else None,
            "items": len(digest.items) if digest else 0,
            "content_head": content[:160].replace("\n", " ")}


def main() -> int:
    key = load_key()
    if not key:
        print("NVIDIA_API_KEY не найден (.env)")
        return 2
    image = fixture()
    image_b64 = base64.b64encode(image).decode("ascii")
    prompt = load_system_prompt("ru")
    print(f"NIM probe, fixture {len(image) / 1024:.0f} КБ\n")
    results = []
    for model in CANDIDATES:
        result = probe(model, image_b64, prompt, key)
        results.append(result)
        mark = "DIGEST" if result.get("digest_ok") else \
            ("HTTP-ERR" if not result.get("ok") else "no-digest")
        print(f"[{mark:8}] {model}: {result.get('latency')}s, "
              f"finish={result.get('finish')}")
        if result.get("dish"):
            print(f"           dish={result['dish']!r}, items={result['items']}")
        if result.get("parse_error"):
            print(f"           {result['parse_error']}")
        if result.get("error"):
            print(f"           {str(result['error'])[:200]}")
    print("\nИтог:")
    good = [r["model"] for r in results if r.get("digest_ok")]
    print(f"  валидных дигестов: {len(good)} из {len(results)}")
    for g in good:
        print(f"   - {g}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
