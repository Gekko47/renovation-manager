# syntax=docker/dockerfile:1
# Base image hygiene (Phase 3A, S36): Debian 13 (trixie) tags verified available
# for the pinned Python version and digest-pinned below. Re-measure with Trivy
# before changing base images or allowlist rows.
FROM python:3.13.18-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS base
ARG APP_VERSION=v1.0.0-rc2
ARG APP_REVISION=unknown
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
LABEL org.opencontainers.image.title="renovation-manager-backend" \
      org.opencontainers.image.description="Renovation Manager Django API and workers" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${APP_REVISION}" \
      org.opencontainers.image.source="https://example.invalid/renovation-manager" \
      org.opencontainers.image.licenses="Proprietary"
# Apply Debian security updates not yet baked into the pinned base tag.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
RUN groupadd -r app && useradd -r -g app -u 10001 app

FROM base AS builder
# Keep the build-tool pin aligned with Makefile/CI (uv 0.13.15, digest-pinned).
COPY --from=ghcr.io/astral-sh/uv:0.13.15@sha256:9e1afff0fa28872489c48436636abdb8b81f1a7cb4ad2052e73cb28b834f0027 /uv /uvx /bin/
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM base AS runtime
# Phase 4A (ADR 0045): matching PostgreSQL 17 client tools for in-container
# backup_bundle/backup_verify/restore_bundle (Debian 13 trixie ships 17).
# Installed before USER app; runtime stays non-root.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-17 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=builder /app/.venv /app/.venv
COPY config ./config
COPY apps ./apps
COPY manage.py ./
COPY entrypoint.sh ./entrypoint.sh
ENV PATH="/app/.venv/bin:$PATH" HOME=/tmp
RUN chmod +x ./entrypoint.sh \
    && mkdir -p /data/media /data/backups /data/secrets \
    && chmod 700 /data/secrets /data/backups \
    && chown -R app:app /app /data \
    && rm -rf /usr/local/lib/python3.13/site-packages/pip \
        /usr/local/lib/python3.13/site-packages/pip-*.dist-info \
        /usr/local/lib/python3.13/ensurepip \
        /usr/local/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip3.13
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health/live')" || exit 1
# S23 (ADR 0029) + ADR 0044: production processes fail closed before exec'ing
# the command; RUN_BOOTSTRAP=true on backend runs preflight + bootstrap first.
ENTRYPOINT ["/app/entrypoint.sh"]
# GUNICORN_WORKERS (documented default 3) is honored through the shell; exec
# keeps gunicorn as PID 1 replacement for signal handling.
ENV GUNICORN_WORKERS=3
CMD ["sh", "-c", "exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers \"${GUNICORN_WORKERS:-3}\""]
