# CalSnap Landing

Static landing page for the CalSnap bot (Telegram bot + Mini App).
No build step: HTML, CSS and plain JavaScript.

## Run locally

```
python3 -m http.server 8080
# http://localhost:8080
```

## Deploy to Vercel

Option 1: a GitHub repository (recommended)

1. Create a `calsnap-landing` repository and push this folder.
2. On vercel.com: Add New Project -> Import Git Repository (Vercel detects a
   static site, no build needed).
3. Production Branch: main. Every push to main deploys automatically.

Option 2: CLI

```
vercel login
vercel --prod
```

## Commands

```
npx vercel --version      # check the CLI
npx vercel login          # sign in
npx vercel --prod         # deploy
```

Token for CI: create it at vercel.com/account/tokens (VERCEL_TOKEN) to deploy
without an interactive sign-in.
