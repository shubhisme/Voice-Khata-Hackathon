#!/bin/sh
# api container entrypoint: migrate, seed, serve. Runs as the non-root `app` user.
set -eu

attempt=1
max_attempts=10
until alembic upgrade head; do
  if [ "$attempt" -ge "$max_attempts" ]; then
    echo "[start-api] migrations failed after $max_attempts attempts; giving up" >&2
    exit 1
  fi
  echo "[start-api] migrations failed (attempt $attempt/$max_attempts); retrying in 3s" >&2
  attempt=$((attempt + 1))
  sleep 3
done

echo "[start-api] running seed hook"
python -m app.seed

echo "[start-api] starting uvicorn on 0.0.0.0:8000"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-server-header
