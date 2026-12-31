# CalSnap: Telegram-бот для подсчёта калорий по фото

> Статус: MVP функционал закрыт (2026-11-06), идёт пост-MVP
> стабилизация.
> Последнее обновление: 2026-11-12.

## Интерфейс

<p align="center">
  <img src="docs/screenshots/dashboard-dark.png" width="49%" alt="Calorie Tracker dashboard, dark theme">
  <img src="docs/screenshots/dashboard-light.png" width="49%" alt="Calorie Tracker dashboard, light theme">
</p>

Веб-панель с примером данных. Её код в ветке [feat/web-dashboard](https://github.com/wladimirkarpicki/ai-calorie-tracker/tree/feat/web-dashboard/web).

## Что это

Telegram-бот, который по фотографии блюда определяет калорийность и БЖУ,
считает дневной рацион (итог за день), выдаёт статистику за период
и рекомендации.

## Структура репозитория

```
backend/            бот и API (Python)
  src/calsnap/
    core/           чистые функции: нутриенты, валидация дигеста,
                    норма (Миффлин-Сан Жеору), лимиты
    vision/         цепочка фолбэков OpenRouter + промпты
    bot/            хендлеры aiogram, i18n (RU/EN), initData HMAC,
                    конфиг, форматирование карточек
    db/             модели SQLAlchemy, дневной итог
    api/            Mini App BFF (FastAPI)
  prompts/          системные промпты RU и EN
  tests/            55 тестов (unittest, без сторонних зависимостей)
miniapp/            Mini App (Vite + React + TS)
  src/tokens.css    токены из кита ~/.dsh/tokens
  src/components/   Ring, MacroBar, MealCard, Select, PlanCard...
  src/screens/      Today, Stats, Profile, Paywall (RU/EN, 2 темы)
deploy/             nginx для раздачи Mini App и /api
.github/workflows/  CI: ruff, pytest, гейты emoji/hardcode
docker-compose.yml  bot, worker, api, postgres, redis, nginx
```

## Стенды и CI/CD

- Ветвь `dev` -> тестовый стенд (cd-test.yml): автодеплой, порты 180/8081.
- Ветвь `main` -> прод (cd-prod.yml): ручной approve, порт 80.
- Образы в GHCR: `ghcr.io/<repo>/backend:<prod|test|...>`; деплой -
  rsync + `docker compose -f docker-compose.yml -f docker-compose.<stand>.yml up -d`,
  доступы к серверам через секреты `TEST_DEPLOY_*`, `PROD_DEPLOY_*`.
- Бенчмарк vision: `benchmark/` (фикстуры, манифест, `run.py`).
- Mini App собирается в `miniapp/dist` и раздаётся nginx (deploy/nginx.conf).

## Быстрый старт (dev)

```
# тесты ядра (встроенным Python достаточно)
python -m unittest discover -s backend/tests -t backend

# полный стек
cp .env.example .env    # заполнить BOT_TOKEN и OPENROUTER_API_KEY
docker compose up --build

# Mini App
cd miniapp && npm install && npm run dev
```

## Правила работы над проектом

- Все цифры в документах - только из проверенных источников со ссылкой.
  Нет источника - пишем "нет данных" вместо оценки.
- Никаких эмодзи в документах, коде, коммитах и интерфейсе.
- Тире (em dash, en dash) не используем: двоеточие, запятая, скобки.
- Если будет Mini App или веб-превью - оно собирается по дизайн-системе
  репозитория (токены, восемь состояний, мобайл-ферст, никакого native select,
  гейты `verify_*` и `lint_*` запускаются перед сдачей).
