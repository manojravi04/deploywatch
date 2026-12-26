FROM python:3.14-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/
RUN useradd --create-home app && mkdir /app && chown app /app
USER app
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
COPY --chown=app pyproject.toml uv.lock ./

# Test tools, tests and auto-reload.
FROM base AS dev
RUN uv sync --locked
COPY --chown=app . .
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --reload --reload-dir app"]

FROM base AS prod
RUN uv sync --locked --no-dev --compile-bytecode
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
# Only the web container can reach this port, so its X-Forwarded-For header can be trusted.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --proxy-headers --forwarded-allow-ips '*'"]
