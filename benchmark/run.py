"""Раннер бенчмарка vision: прогон фикстур по цепочке моделей.

Локальный запуск с ключом OpenRouter:

    set OPENROUTER_API_KEY=sk-or-...
    python benchmark/run.py --limit 15 --models all --out results/

Вывод: results/run_<timestamp>.json и .csv с метриками по моделям.
Стандартная библиотека (urllib), без внешних зависимостей.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from urllib import request as urlrequest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend" / "src"))

from calsnap.core.digest import DigestError, parse_digest  # noqa: E402
from calsnap.vision.chain import (  # noqa: E402
    MVP_FREE_CHAIN,
    build_payload,
    data_url,
)
from calsnap.vision.prompt import load_system_prompt  # noqa: E402

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


def load_manifest() -> list[dict]:
    path = HERE / "manifest.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def call_model(model: str, system_prompt: str, image_bytes: bytes,
               api_key: str, timeout: float = 90.0) -> dict:
    payload = build_payload(model, system_prompt, image_bytes)
    req = urlrequest.Request(
        OPENROUTER_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}",
                 "Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # сетевые ошибки и 429 тоже учитываем
        return {"ok": False, "error": str(exc),
                "latency": time.perf_counter() - started}
    latency = time.perf_counter() - started
    choices = body.get("choices") or []
    content = choices[0].get("message", {}).get("content") if choices else None
    if not content:
        return {"ok": False, "error": "empty body", "latency": latency}
    try:
        digest = parse_digest(json.loads(content))
    except (DigestError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": f"invalid digest: {exc}",
                "latency": latency}
    return {"ok": True, "digest": digest, "latency": latency}


def digest_range_mid(digest) -> float:
    """Оценка ккал из ответа модели (в боте уточняется по базе продуктов)."""
    p = sum(i.grams * 0.08 for i in digest.items)
    f = sum(i.grams * 0.06 for i in digest.items)
    c = sum(i.grams * 0.15 for i in digest.items)
    a = digest.alcohol_grams
    kcal = p * 4 + f * 9 + c * 4 + a * 7
    spread = 1 - digest.range_pct / 100
    return kcal * (spread + 1) / 2


def score(digest, reference: dict) -> dict:
    items_sum = sum(i.grams for i in digest.items)
    estimate_kcal = digest_range_mid(digest)
    ref_kcal = reference.get("kcal")
    error = abs(estimate_kcal - ref_kcal) if ref_kcal else None
    return {
        "dish": digest.dish,
        "grams_model": digest.total_grams,
        "items_grams": items_sum,
        "kcal_estimate": round(estimate_kcal, 1),
        "kcal_reference": ref_kcal,
        "abs_error": error,
        "rel_error": (error / ref_kcal) if (error and ref_kcal) else None,
        "confidence": digest.confidence,
        "alcohol_grams": digest.alcohol_grams,
    }


def median(values: list[float]) -> float | None:
    clean = sorted(v for v in values if v is not None)
    if not clean:
        return None
    mid = len(clean) // 2
    if len(clean) % 2:
        return clean[mid]
    return (clean[mid - 1] + clean[mid]) / 2


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--models", type=str, default="all")
    parser.add_argument("--out", type=str, default=str(HERE / "results"))
    parser.add_argument("--lang", type=str, default="ru")
    args = parser.parse_args()

    import os

    api_key = os.getenv("OPENROUTER_API_KEY", "")
    if not api_key:
        print("OPENROUTER_API_KEY is required (create in OpenRouter dashboard)")
        return 2

    manifest = load_manifest()
    if not manifest:
        print("manifest.jsonl is empty: add fixtures and references first")
        return 2

    models = list(MVP_FREE_CHAIN) if args.models == "all" else \
        [m.strip() for m in args.split(",") if m.strip()]
    system_prompt = load_system_prompt(args.lang)
    fixtures_dir = HERE / "fixtures"
    rows: list[dict] = []
    per_model: dict[str, dict] = {}

    for entry in manifest[: args.limit]:
        image_path = fixtures_dir / entry["file"]
        if not image_path.exists():
            continue
        image_bytes = image_path.read_bytes()
        for model in models:
            result = call_model(model, system_prompt, image_bytes, api_key)
            row = {"file": entry["file"], "model": model,
                   **{k: result[k] for k in ("ok", "error", "latency")}}
            if result.get("ok"):
                row.update(score(result["digest"], entry))
            rows.append(row)
            stats = per_model.setdefault(model, {"n": 0, "ok": 0, "errors": 0,
                                                 "latency": [], "abs": [],
                                                 "rel": []})
            stats["n"] += 1
            if result.get("ok"):
                stats["ok"] += 1
                stats["latency"].append(result["latency"])
                sc = score(result["digest"], entry)
                if sc["abs_error"] is not None:
                    stats["abs"].append(sc["abs_error"])
                if sc["rel_error"] is not None:
                    stats["rel"].append(sc["rel_error"])
            else:
                stats["errors"] += 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    summary = {
        "models": {
            m: {
                "n": s["n"],
                "valid_rate": round(s["ok"] / s["n"], 3) if s["n"] else None,
                "median_abs_error_kcal": median(s["abs"]),
                "median_rel_error": median(s["rel"]),
                "p50_latency_s": median(s["latency"]),
            } for m, s in per_model.items()
        }
    }
    json_path = out_dir / f"run_{stamp}.json"
    csv_path = out_dir / f"run_{stamp}.csv"
    json_path.write_text(json.dumps({"summary": summary, "rows": rows},
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=sorted({k for r in rows for k in r}))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"saved: {json_path}")
    print(f"saved: {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
