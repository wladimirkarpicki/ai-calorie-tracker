"""Смок-тест vision-цепочки через реальный OpenRouter API.

Запуск (ключ уже в .env):

    python benchmark/smoke_vision.py

Генерирует тестовые изображения (или берёт benchmark/fixtures/*.jpg,
если они есть) и прогоняет каждую модель цепочки. Проверяем:
ключ работает, цепочка отвечает, latency, валидность дигеста, какая
модель отвечает. Это инфраструктурный тест, не тест точности
(точность - на реальных фото из manifest.jsonl).
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend" / "src"))

from calsnap.vision.chain import (  # noqa: E402
    MVP_FREE_CHAIN,
    analyze_image,
)
from calsnap.vision.http import UrllibClient  # noqa: E402
from calsnap.vision.prompt import load_system_prompt  # noqa: E402


def load_api_key() -> str:
    key = os.getenv("OPENROUTER_API_KEY", "")
    if not key:
        env_path = HERE.parent / ".env"
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                if line.startswith("OPENROUTER_API_KEY="):
                    return line.split("=", 1)[1].strip()
    return key


def make_synthetic_plate() -> bytes:
    """Синтетическое 'блюдо': тарелка с цветными зонами. Только для
    проверки инфраструктуры, не для тестов точности."""
    from io import BytesIO

    from PIL import Image, ImageDraw

    img = Image.new("RGB", (900, 700), (245, 240, 235))
    draw = ImageDraw.Draw(img)
    draw.ellipse([80, 60, 820, 640], fill=(255, 255, 255),
                 outline=(200, 200, 200), width=4)
    draw.ellipse([200, 150, 470, 420], fill=(214, 168, 90))     # рис
    draw.ellipse([460, 260, 700, 470], fill=(150, 110, 70))     # мясо
    draw.ellipse([260, 400, 520, 580], fill=(110, 150, 80))     # овощи
    buffer = BytesIO()
    img.save(buffer, format="JPEG", quality=88)
    return buffer.getvalue()


def pick_fixture() -> tuple[bytes, str]:
    fixtures = HERE / "fixtures"
    if fixtures.exists():
        images = sorted(fixtures.glob("*.jpg")) + sorted(fixtures.glob("*.jpeg"))
        if images:
            return images[0].read_bytes(), images[0].name
    return make_synthetic_plate(), "synthetic_plate.jpg"


def main() -> int:
    api_key = load_api_key()
    if not api_key:
        print("OPENROUTER_API_KEY не найден (.env или переменная окружения)")
        return 2

    image_bytes, name = pick_fixture()
    print(f"fixture: {name} ({len(image_bytes) / 1024:.0f} КБ)")
    system_prompt = load_system_prompt("ru")
    client = UrllibClient()

    for model in MVP_FREE_CHAIN:
        started = time.perf_counter()
        try:
            result = analyze_image(
                image_bytes=image_bytes,
                system_prompt=system_prompt,
                client=client,
                api_key=api_key,
                chain=(model,),
            )
            latency = time.perf_counter() - started
            print(f"OK   {model}: {latency:.1f}с, ответил: {result.model}")
            print(f"     dish={result.digest.dish!r}, "
                  f"items={len(result.digest.items)}, "
                  f"total_grams={result.digest.total_grams}, "
                  f"confidence={result.digest.confidence}")
        except Exception as exc:
            latency = time.perf_counter() - started
            print(f"FAIL {model}: {latency:.1f}с, {type(exc).__name__}: {exc}")

    print("\nПримечание: на синтетическом изображении качество не меряем;")
    print("для метрик точности нужны реальные фото в benchmark/fixtures/")
    print("и эталоны в benchmark/manifest.jsonl, затем benchmark/run.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

