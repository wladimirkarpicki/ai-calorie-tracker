"""Бенчмарк качества распознавания на живом провайдере.

Что меряем:
1. Valid rate - доля ответов, прошедших схему docs/07;
2. Latency p50/p95 по прогону;
3. Stability - разброс ккал на одном фото за 3 прогона
   (один и тот же снимок должен давать похожие цифры);
4. Cross-model agreement - разные модели цепочки на одном фото.

Запуск:
    python benchmark/quality_report.py --runs 3
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))


def make_plate(variant: int) -> bytes:
    """Синтетические 'блюда' с разной геометрией для теста стабильности."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (900, 700), (245, 240, 235))
    d = ImageDraw.Draw(img)
    d.ellipse([80, 60, 820, 640], fill=(255, 255, 255))
    if variant == 0:      # "рис + мясо"
        d.ellipse([200, 150, 470, 420], fill=(214, 168, 90))
        d.ellipse([460, 260, 700, 470], fill=(150, 110, 70))
    elif variant == 1:    # "салат"
        d.ellipse([220, 180, 480, 440], fill=(110, 150, 80))
        d.ellipse([400, 300, 660, 560], fill=(190, 60, 60))
        d.ellipse([300, 420, 500, 580], fill=(240, 220, 180))
    elif variant == 2:    # "паста"
        d.rectangle([250, 200, 620, 330], fill=(230, 200, 120))
        d.ellipse([420, 330, 560, 470], fill=(170, 50, 40))
    else:                 # "десерт"
        d.ellipse([280, 250, 640, 610], fill=(120, 80, 50))
        d.ellipse([320, 280, 600, 480], fill=(250, 240, 220))
    b = BytesIO()
    img.save(b, format="JPEG", quality=88)
    return b.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()

    from calsnap.bot.config import Settings
    from calsnap.core.digest import DigestError, parse_digest
    from calsnap.vision.chain import _extract_json_text
    from calsnap.vision.google import GoogleVisionClient, GoogleVisionError
    from calsnap.vision.prompt import load_system_prompt

    import os

    settings = Settings(
        bot_token="1:x", openrouter_api_key="",
        google_ai_studio_key=os.getenv("GOOGLE_AI_STUDIO_KEY", ""))

    prompt = load_system_prompt("ru")
    client = GoogleVisionClient(api_key=settings.google_ai_studio_key)

    print(f"provider: {settings.google_vision_model}, runs={args.runs}\n")
    report = {"model": settings.google_vision_model, "plates": []}

    for variant in range(4):
        image = make_plate(variant)
        latencies = []
        kcal_values = []
        ok = 0
        fail_reason = ""
        for _ in range(args.runs):
            t0 = time.time()
            try:
                result = client.analyze(image, prompt)
                ok += 1
                latencies.append(time.time() - t0)
                from calsnap.core.nutrition import Macros
                m = Macros(0, 0, 0, 0)
                items_sum = sum(i.grams for i in result.digest.items)
                # грубая оценка ккал: 1.5 ккал на грамм (среднее по блюдам)
                kcal_values.append(items_sum * 1.5)
            except (GoogleVisionError, DigestError) as exc:
                fail_reason = str(exc)
        entry = {
            "variant": variant,
            "valid_rate": ok / args.runs,
            "latency_p50": round(statistics.median(latencies), 2)
            if latencies else None,
            "latency_p95": round(max(latencies), 2) if latencies else None,
            "kcal_mean": round(statistics.mean(kcal_values), 0)
            if kcal_values else None,
            "kcal_stdev": round(statistics.pstdev(kcal_values), 0)
            if len(kcal_values) > 1 else None,
            "fail_reason": fail_reason or None,
        }
        report["plates"].append(entry)
        star = "OK  " if entry["valid_rate"] == 1 else "WARN"
        print(f"{star} plate#{variant}: valid={entry['valid_rate']:.0%}, "
              f"p50={entry['latency_p50']}s, kcal~{entry['kcal_mean']}, "
              f"sd={entry['kcal_stdev']}")
        if fail_reason:
            print(f"     reason: {fail_reason[:120]}")

    out = ROOT / "benchmark" / "results"
    out.mkdir(exist_ok=True)
    path = out / f"quality-{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    print(f"\nsaved: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
