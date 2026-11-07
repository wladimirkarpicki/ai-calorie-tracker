# CalSnap Landing

Статический лендинг бота CalSnap (Telegram-бот + Mini App).
Без сборки: HTML + CSS + ванильный JS.

## Локальный запуск

```
python3 -m http.server 8080
# http://localhost:8080
```

## Деплой на Vercel

Вариант 1: репозиторий на GitHub (рекомендуется)

1. Создать репозиторий `calsnap-landing` и запушить эту папку.
2. На vercel.com: Add New Project -> Import Git Repository (Vercel
   сам определит статику, build не нужен).
3. Production Branch: main. Каждый пуш в main = автодеплой.

Вариант 2: CLI

```
vercel login
vercel --prod
```

## Команда

```
npx vercel --version      # проверка CLI
npx vercel login          # авторизация
npx vercel --prod         # деплой
```

Токен для CI: создать на vercel.com/account/tokens (VERCEL_TOKEN),
тогда деплой возможен без интерактивного входа.
