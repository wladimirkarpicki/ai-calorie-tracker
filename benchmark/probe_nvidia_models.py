"""Проба всех кандидатов vision в NVIDIA NIM: кто отвечает валидным JSON."""

from __future__ import annotations

import base64
import json
import sys
import time
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))

from calsnap.core.digest import DigestError, parse_digest  # noqa: E402
from calsnap.vision.chain import _extract_json_text  # noqa: E402
from calsnap.vision.prompt import load_system_prompt  # noqa: E402

NIM = "https://integrate.api.nvidia.com/v1/chat/completions"

CANDIDATES = [
    "meta/llama-3.2-90b-vision-instruct",
    "meta/llama-3.2-11b-vision-instruct",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia/nemotron-nano-3-30b-a3b",
    "moonshotai/kimi-k2.6",
    "z-ai/glm-5.3-flash",
    "deepseek-ai/deepseek-v4.1-flash",
    "microsoft/phi-3-vision-128k-instruct",
]


def load_key() -> str:
    import os

    key = os.getenv("NVIDIA_API_KEY", "")
    if not key:
        env = ROOT / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8-sig").splitlines():
                if line.startswith("NVIDIA_API_KEY="):
                    return line.split("=", 1)[1].strip()
    return key


def fixture() -> bytes:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (900, 700), (245, 240, 235))
    d = ImageDraw.Draw(img)
    d.ellipse([80, 60, 820, 640], fill=(255, 255, 255))
    d.ellipse([200, 150, 470, 420], fill=(214, 168, 90))
    d.ellipse([460, 260, 700, 470], fill=(150, 110, 70))
    b = BytesIO()
    img.save(b, format="JPEG", quality=88)
    return b.getvalue()


def probe(model: str, image: bytes, prompt: str, key: str):
    from urllib import error as urlerror
    from urllib import request as urlrequest

    payload = {
        "model": model,
        "max_tokens": 700,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": [
                {"type": "text", "text": "Оцени блюдо на фото"},
                {"type": "image_url", "image_url": {
                    "url": "data:image/jpeg;base64,"
                           + base64.b64encode(image).decode()}},
            ]},
        ],
    }
    req = urlrequest.Request(
        NIM, data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json",
                 "Accept": "application/json"},
        method="POST")
    started = time.perf_counter()
    try:
        with urlrequest.urlopen(req, timeout=120) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urlerror.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")[:150]
        return {"model": model, "ok": False, "err": f"http {exc.code} {raw}"}
    except Exception as exc:
        return {"model": model, "ok": False, "err": f"{type(exc).__name__}"}
    latency = round(time.perf_counter() - started, 1)
    choices = body.get("choices") or []
    content = choices[0].get("message", {}).get("content") if choices else None
    finish = choices[0].get("finish_reason") if choices else None
    json_text = _extract_json_text(str(content or ""))
    digest = None
    err = ""
    if json_text:
        try:
            digest = parse_digest(json.loads(json_text))
        except DigestError as exc:
            err = exc.code
    elif content:
        err = "no json"
    return {"model": model, "ok": True, "latency": latency,
            "finish": finish, "digest": digest is not None,
            "err": err, "content": str(content or "")[:100]}


def main() -> int:
    key = load_key()
    if not key:
        print("NVIDIA_API_KEY не найден")
        return 2
    image = fixture()
    prompt = load_system_prompt("ru")
    good = []
    for model in CANDIDATES:
        r = probe(model, image, prompt, key)
        if r.get("ok") and r.get("digest"):
            print(f"DIGEST  {model}: {r['latency']}s finish={r['finish']}")
            good.append(model)
        elif r.get("ok"):
            print(f"NO-JSON {model}: {r['latency']}s finish={r['finish']} "
                  f"({r['err']}) head={r['content'][:60]!r}")
        else:
            print(f"FAIL    {model}: {r['err']}")
    print(f"\nпригодны: {len(good)}")
    for m in good:
        print(f"  - {m}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
