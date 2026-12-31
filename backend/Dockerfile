FROM python:3.12-slim AS backend

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 curl ffmpeg && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
COPY src ./src

RUN pip install --no-cache-dir -e .

# Alembic: the deploy workflows run `alembic upgrade head` inside this image.
COPY alembic.ini ./
COPY migrations ./migrations

# System prompts read by photo and text recognition.
COPY prompts ./prompts

EXPOSE 8080

CMD ["python", "-m", "calsnap.bot_main"]
