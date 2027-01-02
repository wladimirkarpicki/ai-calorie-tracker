# AI Calorie Tracker: a Telegram bot that counts calories from a photo

> Status: MVP feature-complete (2026-11-06), post-MVP stabilisation in progress.
> Last updated: 2027-01-02.

## Interface

The bot in Telegram: a meal estimated from a photo, and the profile, the day's
total and the menu.

<p align="center">
  <img src="docs/screenshots/telegram-photo.jpg" width="49%" alt="Telegram bot estimates calories and macros from a photo of a plate">
  <img src="docs/screenshots/telegram-menu.jpg" width="49%" alt="Telegram bot shows the profile, the day's total and the menu">
</p>

<p align="center">
  <img src="docs/screenshots/dashboard-dark.png" width="49%" alt="AI Calorie Tracker dashboard, dark theme">
  <img src="docs/screenshots/dashboard-light.png" width="49%" alt="AI Calorie Tracker dashboard, light theme">
</p>

A web dashboard with sample data. How to run it:
[web/README.md](https://github.com/wladimirkarpicki/ai-calorie-tracker/blob/main/web/README.md).

## What it is

A Telegram bot that estimates calories, protein, fat and carbs from a photo of
a dish, adds up the day's intake, and gives statistics for a period along with
recommendations.

A packaged product can be logged by its barcode: send the bot a photo of the
barcode, or type the digits under the bars. The bot looks the product up in
Open Food Facts and offers a portion to save, without a model.

## Repository layout

Components, data flow and deployment:
[docs/ARCHITECTURE.md](https://github.com/wladimirkarpicki/ai-calorie-tracker/blob/main/docs/ARCHITECTURE.md).

```
backend/            bot and API (Python)
  src/calsnap/
    core/           pure functions: nutrients, digest validation,
                    daily norm (Mifflin-St Jeor), limits
    vision/         photo and text recognition (Google AI Studio,
                    with a fallback chain) and prompts
    bot/            aiogram handlers, i18n (RU/EN), initData HMAC,
                    config, card formatting
    db/             SQLAlchemy models, daily rollup
    api/            Mini App and web dashboard BFF (FastAPI)
  prompts/          system prompts, RU and EN
  tests/            unit and async tests
miniapp/            Telegram Mini App (Vite + React + TS)
  src/tokens.css    design tokens
  src/components/   calorie ring, macro bar, meal card, controls
  src/screens/      Today, Stats, Profile and more (RU/EN, 2 themes)
web/                web dashboard (Vite + React + TS)
api/                serverless entry point for the dashboard demo
deploy/             nginx config for the Mini App and /api
.github/workflows/  CI: ruff, pytest, emoji and hardcode gates
docker-compose.yml  bot, worker, api, postgres, redis, nginx
```

## Environments and CI/CD

- Branch `dev` -> test environment (`cd-test.yml`): every push builds the image
  and deploys it to the test server, ports 180/8081.
- Branch `main`: CI runs on every push. Production (`cd-prod.yml`) is started
  only by hand, with a confirmation, port 80.
- Images go to GHCR: `ghcr.io/<repo>/backend:<tag>`. Deployment is rsync +
  `docker compose -f docker-compose.yml -f docker-compose.<env>.yml up -d`,
  with server access through the `TEST_DEPLOY_*` and `PROD_DEPLOY_*` secrets.
- No server is connected yet: these secrets are not set, so the test deploy step
  is skipped and the bot runs locally through Docker Compose.
- Vision benchmark: `benchmark/` (fixtures, manifest, `run.py`).
- The Mini App builds into `miniapp/dist` and is served by nginx
  (`deploy/nginx.conf`).

## Quick start (dev)

```
# core tests (plain Python is enough)
python -m unittest discover -s backend/tests -t backend

# full stack
cp .env.example .env    # fill in BOT_TOKEN and GAISK
docker compose up --build

# Mini App
cd miniapp && npm install && npm run dev
```

## Project rules

- Every figure in the documents comes from a verified source, with a link.
  Without a source we write "no data" instead of an estimate.
- No emoji in documents, code, commits or the interface.
- No em or en dashes: use a colon, a comma or brackets.
- Any Mini App or web preview is built on the repository's design system
  (tokens, eight states, mobile first, no native select; the `verify_*` and
  `lint_*` gates run before handover).
