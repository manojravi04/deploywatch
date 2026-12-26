# Development image: includes test tools and auto-reload. Release image comes in Phase 5.
FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/
RUN useradd --create-home app && mkdir /app && chown app /app
USER app
WORKDIR /app
COPY --chown=app pyproject.toml uv.lock ./
RUN uv sync --locked
COPY --chown=app . .
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --reload --reload-dir app"]
