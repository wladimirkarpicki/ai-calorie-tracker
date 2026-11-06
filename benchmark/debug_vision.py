"""Диагностика OpenRouter: один прямой запрос, печать полного ответа."""

from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path
from urllib import error as urlerror
from urllib import request as urlrequest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend" / "src"))

from calsnap.vision.prompt import load_system_prompt  # noqa: E402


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


def image_from_fixture() -> bytes:
    fixtures = HERE / "fixtures"
    images = sorted(fixtures.glob("*.jpg")) + sorted(fixtures.glob("*.jpeg"))
    if images:
        return images[0].read_bytes()
    from io import BytesIO

    from PIL import Image, ImageDraw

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


def call(model: str, image_b64: str, system_prompt: str, api_key: str) -> dict:
    payload = {
        "model": model,
        "max_tokens": 400,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": [
                {"type": "text", "text": "Опиши блюдо на фото"},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
            ]},
        ],
    }
    req = urlrequest.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}",
                 "Content-Type": "application/json",
                 "HTTP-Referer": "https://calsnap.local",
                 "X-Title": "CalSnap debug"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urlrequest.urlopen(req, timeout=90) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return {"ok": True, "status": resp.status,
                "latency": round(time.perf_counter() - started, 1),
                "body": body}
    except urlerror.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = raw[:500]
        return {"ok": False, "status": exc.code,
                "latency": round(time.perf_counter() - started, 1),
                "body": parsed}


def main() -> int:
    key = load_api_key()
    if not key:
        print("нет ключа")
        return 2
    image = image_from_fixture()
    image_b64 = base64.b64encode(image).decode("ascii")
    prompt = load_system_prompt("ru")[:200]

    # 1. Получить список free vision-моделей
    req = urlrequest.Request(
        "https://openrouter.ai/api/v1/models?max_price=0",
        headers={"Authorization": f"Bearer {key}"})
    with urlrequest.urlopen(req, timeout=30) as resp:
        models = json.loads(resp.read().decode("utf-8")).get("data", [])
    vision_free = [m["id"] for m in models
                   if "image" in " ".join(m.get("architecture", {}).get(
                       "input_modalities", []))]
    print(f"free-моделей с vision в каталоге: {len(vision_free)}")
    for m in vision_free[:20]:
        print("  -", m)

    # 2. Один реальный вызов первой vision-модели
    target = vision_free[0] if vision_free else "nvidia/nemotron-3.5-super-vl:free"
    print(f"\nдиректный вызов: {target}")
    result = call(target, image_b64, prompt, key)
    print(json.dumps(result, ensure_ascii=False, indent=2)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
