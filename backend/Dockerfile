# syntax=docker/dockerfile:1
FROM python:3.13.18-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
# Apply Debian security updates not yet baked into the pinned base tag.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
RUN groupadd -r app && useradd -r -g app -u 10001 app

FROM base AS builder
# Keep the build-tool pin aligned with Makefile/CI (uv 0.13.15).
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /uvx /bin/
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM base AS runtime
COPY --from=builder /app/.venv /app/.venv
COPY config ./config
COPY apps ./apps
COPY manage.py ./
COPY entrypoint.sh ./entrypoint.sh
ENV PATH="/app/.venv/bin:$PATH" HOME=/tmp
RUN chmod +x ./entrypoint.sh \
    && mkdir -p /data/media \
    && chown -R app:app /app /data/media \
    && rm -rf /usr/local/lib/python3.13/site-packages/pip \
        /usr/local/lib/python3.13/site-packages/pip-*.dist-info \
        /usr/local/lib/python3.13/ensurepip \
        /usr/local/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip3.13
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health/live')" || exit 1
# S23 (ADR 0029): production processes fail closed before exec'ing the command.
ENTRYPOINT ["/app/entrypoint.sh"]
# GUNICORN_WORKERS (documented default 3) is honored through the shell; exec
# keeps gunicorn as PID 1 replacement for signal handling.
ENV GUNICORN_WORKERS=3
CMD ["sh", "-c", "exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers \"${GUNICORN_WORKERS:-3}\""]
