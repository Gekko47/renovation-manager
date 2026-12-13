# syntax=docker/dockerfile:1
FROM python:3.13.7-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
RUN groupadd -r app && useradd -r -g app -u 10001 app

FROM base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9.7 /uv /uvx /bin/
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM base AS runtime
COPY --from=builder /app/.venv /app/.venv
COPY config ./config
COPY apps ./apps
COPY manage.py ./
ENV PATH="/app/.venv/bin:$PATH" HOME=/tmp
RUN mkdir -p /data/media && chown -R app:app /app /data/media
USER app
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
