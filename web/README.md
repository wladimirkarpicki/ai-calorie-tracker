# AI Calorie Tracker: web dashboard

React + Vite dashboard over the CalSnap BFF: daily summary, meal logging (photo,
text, barcode, repeat), history with CSV export, progress and profile.

## Local demo

```sh
cd web && npm install && npm run build
cd ../backend && pip install -e ".[dev]"
uvicorn calsnap.api.demo:app
```

Open http://127.0.0.1:8000. The demo uses SQLite with 30 days of sample data.
Photo and text recognition need `GOOGLE_AI_STUDIO_KEY`; barcode lookup uses
Open Food Facts and needs no key. `calsnap.api.demo` signs in a sample user
without Telegram: never expose it as a production service.
