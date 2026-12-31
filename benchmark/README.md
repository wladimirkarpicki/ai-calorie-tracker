# Recognition accuracy benchmark (vision)

Goal: measure how accurately each model in the chain counts calories and macros
from a photo, and choose the production configuration.

## Layout

```
benchmark/
  fixtures/                   dish photos (jpg), one dish per file
  fixtures/build_from_hf.py   builds fixtures from an open dataset
  fixtures/manifest.jsonl     reference: file, weight, kcal, macros, source
  accuracy.py                 absolute accuracy metrics (pure functions)
  accuracy_report.py          live accuracy run on the Google provider
  run.py                      OpenRouter chain runner (fallback path)
  quality_report.py           answer quality: valid rate, latency, stability
  results/                    output: one JSON per run
  manifest.example.jsonl      example fixture with a manual reference
```

## Fixtures with an absolute reference

Source: `shalev396/calorie-lens-data` (a mirror of Nutrition5k, Thames et al.,
CVPR 2021, CC BY 4.0): top-down photos of Google cafeteria dishes where every
ingredient was weighed on kitchen scales. This allows measuring the absolute
error in kcal, grams and macros, not just "the JSON is valid".

```
python benchmark/fixtures/build_from_hf.py --count 12 \
    --out benchmark/fixtures --cache-dir var/hf_cache --pace 1.5
```

No keys needed, it uses the public datasets-server. Strategy (checked with
probes on 2026-11-10):

- dishes: `filter` with a numeric `where` on the selection criteria (443
  candidates, 5 pages). The mirror keeps dishes in a single "train" split;
  asking for a split that does not exist returns 500;
- images: `rows` over overhead/{train,validation,test}, stopping early once the
  selected dish_id values are matched (string `where` and `search` on
  items/overhead return 500/422/timeout);
- pages are cached in var/hf_cache (a rerun downloads only what is missing),
  with retries on 429/5xx using Retry-After and backoff up to 80 s, and pacing
  between requests.

Manifest, one line per dish:

```json
{"file":"n5k_dish_1561662216.jpg","dish_id":"dish_1561662216",
 "dish":"dish_1561662216","grams":193.0,"kcal":300.8,"protein_g":18.6,
 "fat_g":12.4,"carbs_g":28.2,"n_items":17,"license":"cc-by-4.0",
 "reference":"Nutrition5k (CC BY 4.0), per-ingredient weight, kcal/macros from USDA tables",
 "source":"huggingface:shalev396/calorie-lens-data"}
```

Ingredient names are not included: the metrics do not need them and dish_id
gives traceability. Check the `license` field on the dataset card before
building.

## Absolute accuracy metrics

```
python benchmark/accuracy_report.py --lang ru
```

Key: GAISK (env or .env). A run goes: fixture photo -> prompt from
backend/prompts -> model digest -> sum over components (a component's kcal takes
priority over its macros, otherwise a density of 2.0 kcal/g, with the method
reported) -> errors against the reference.

It prints and writes to results/accuracy-<stamp>.json: valid rate, kcal MAE and
MAPE, bias, share of answers within 20%, grams and macro MAE (where covered),
p50/p95 latency and an "always the median" baseline. Tests:
backend/tests/pytest/test_accuracy.py (metrics), test_accuracy_report.py
(runner, offline) and test_build_fixtures.py (builder).

### Google geo restriction

The Gemini API refuses requests from some regions with HTTP 400
FAILED_PRECONDITION "User location is not supported for the API use". The check
depends on the outgoing IP, not on the key, so run the benchmark (or host the
backend) somewhere the API is available, for example in CI.

## Answer quality (validity, stability)

```
python benchmark/quality_report.py --runs 3
```

Valid rate, p50/p95 latency and kcal stability on the same photo.

## OpenRouter chain (fallback path)

```
export OPENROUTER_API_KEY=sk-or-...
python benchmark/run.py --limit 15 --models all --out results/
```

The production provider is Google AI Studio (gemini-3.5-flash-lite);
OpenRouter stays as a fallback behind VISION_PROVIDER=openrouter.

## Selection criteria

- median absolute kcal error: no worse than the leaders in the niche;
- valid answer rate >= 95%;
- p95 latency <= 12 s.
