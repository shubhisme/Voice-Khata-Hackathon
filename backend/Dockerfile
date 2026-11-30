# Image for both the `api` and `worker` services (different commands, same code).
# All runtime deps ship as binary wheels (psycopg[binary], pydantic-core), so no compiler
# or build tools are installed. Nothing secret is copied in: config comes from env at runtime.
FROM python:3.12.16-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --no-create-home \
       --shell /usr/sbin/nologin app

# Dependencies in their own layer: only rebuilt when requirements.txt changes.
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir -r requirements-dev.txt

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY scripts ./scripts

USER app

EXPOSE 8000

# Default command = api (migrate, seed, serve). The worker overrides this in compose.
# Invoked via `sh` so the script works even if a checkout loses the executable bit.
CMD ["sh", "scripts/start-api.sh"]
