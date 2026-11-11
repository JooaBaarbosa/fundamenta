# syntax=docker/dockerfile:1
FROM node:26.12.1-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.14.10-slim-trixie AS app
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 \
    HF_HOME=/hf-cache PATH="/app/backend/.venv/bin:$PATH"
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/backend /hf-cache \
    && chown -R app:app /app /hf-cache
USER app
WORKDIR /app/backend
COPY --chown=app:app backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY --chown=app:app backend/alembic.ini ./
COPY --chown=app:app backend/migrations ./migrations
COPY --chown=app:app backend/src ./src
RUN uv sync --frozen --no-dev
COPY --from=web --chown=app:app /web/dist ./static
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn fundamenta.api.app:create_app --factory --host 0.0.0.0 --port 8000"]
