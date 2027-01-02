# Architecture

AI Calorie Tracker (package name `calsnap`) keeps a food diary and estimates
calories and macros from a photo, a voice note, a text description or a
barcode. This page describes the code on the `main` branch as of 2027-01-02.

## Components

```mermaid
flowchart LR
  TG[Telegram] <--> bot
  miniapp[Mini App] --> nginx --> api
  web[Web dashboard] --> api
  bot -- jobs --> redis[(Redis)]
  redis --> worker
  bot --> db[(PostgreSQL)]
  worker --> db
  api --> db
  worker --> ai[Google AI Studio]
  bot --> ai
  api --> ai
  bot --> off[Open Food Facts]
  api --> off
```

| Component | Code | What it does |
| --- | --- | --- |
| bot | `backend/src/calsnap/bot_main.py`, `bot/` | aiogram bot, long polling: commands, onboarding, text meals, barcode meals (typed or from a photo); puts photo and voice jobs on the queue |
| worker | `worker_main.py`, `worker.py`, `reminders_job.py` | arq worker: photo and voice recognition, meal reminders (every 15 minutes), cleanup of expired photo references (every 5 minutes) |
| api | `api/main.py`, `api/bff.py` | FastAPI backend for the Mini App and the web dashboard |
| miniapp | `miniapp/` | Telegram Mini App (Vite, React, TypeScript), static files served by nginx |
| web | `web/` | browser dashboard (Vite, React, TypeScript) over the same API |
| core | `core/` | pure functions: nutrition, daily norm, digest validation, barcode parsing, export |

Python paths without a prefix are relative to `backend/src/calsnap/`.

## How a meal gets into the diary

- **Photo in Telegram:** the bot first looks for a barcode (see below). If no
  known product is found, it queues a job, the worker downloads the photo,
  resizes it to 1280 px, asks the model, validates the answer, saves the meal
  and edits the progress message.
- **Photo from the Mini App or dashboard:** the API runs the same recognition
  function inside the request.
- **Voice:** the worker transcribes it locally (GigaAM for Russian,
  faster-whisper otherwise or as a fallback), then parses the text as below.
- **Text:** sent to the model together with the expected JSON schema.
- **Barcode:** typed as digits, or read from a photo in the bot with zxing-cpp,
  then looked up in Open Food Facts; no model involved. A photo without a
  barcode, or with one that is not in the database, goes to the model as usual.

A model answer is accepted only if it passes `core/digest.py`, which checks the
"digest" structure: dish, items with grams and macros, confidence.

## AI providers

The default provider is Google AI Studio (`vision/google.py`).
`GOOGLE_MODEL` sets the first model; two more Gemini models are tried if it
fails. For photos, other providers can be switched on by environment
variables:

| Variable | Effect |
| --- | --- |
| `GAISK` (or `GOOGLE_AI_STUDIO_KEY`) | Google AI Studio key |
| `VISION_PROVIDER` | provider tried first (`google` by default) |
| `VISION_CF`, `CF_API_TOKEN`, `CF_ACCOUNT_ID` | add Cloudflare Workers AI |
| `VISION_OPENROUTER`, `OPENROUTER_API_KEY` | add OpenRouter |
| `VISION_NVIDIA`, `NVIDIA_API_KEY` | add NVIDIA NIM |

Text parsing uses Google AI Studio only.

## Data

- PostgreSQL through SQLAlchemy (async). Main tables: `users`, `meals`,
  `meal_items`, `daily_rollups`, `weights`, `events`, `food_ref`
  (`db/models.py`). A user's day is computed in their own time zone.
- Migrations are in `backend/migrations` (Alembic). The bot and the API also
  create missing tables on startup.
- Redis holds the job queue.
- Photos are not kept: `PHOTO_TTL_HOURS` is 0 by default.

## Access

API requests carry Telegram `initData` in the `X-Telegram-Init-Data` header. The
API checks its HMAC signature with the user bot's token, so a user reaches only
their own diary.

## Web dashboard demo on Vercel

`vercel.json` builds `web/` as a static site and sends `/api/*` to
`api/index.py`, which runs `api/demo.py`: the same API over SQLite with 30 days
of sample data and its own demo session. It needs `GAISK` for photo and text
recognition. It is meant to sit behind Vercel Authentication and is not a
production service.

The database is a file in `/tmp` of each server instance. A meal added in the
demo can be missing from some screens, or disappear, when requests reach
different instances.

## Deployment and CI

- `docker-compose.yml`: `db`, `redis`, `bot`, `worker`, `api`, `nginx`.
  `docker-compose.test.yml` and `docker-compose.prod.yml` override it; the
  production one adds HTTPS with Let's Encrypt.
- `ci.yml`: on pushes to `main` and `dev` and on pull requests: ruff, unit and
  async tests, code gates, Mini App build.
- `cd-test.yml`: on pushes to `dev`: builds the image into GHCR and deploys to
  the test server if its secrets are set. They are not set yet, so the deploy
  step is skipped.
- `cd-prod.yml`: manual start with confirmation.
- `benchmark-vision.yml`: recognition accuracy run (`benchmark/`).
- The backend image includes `alembic.ini`, `migrations/` and `prompts/`, so
  the deploy workflows can run `alembic upgrade head` inside it and recognition
  finds its system prompts.
