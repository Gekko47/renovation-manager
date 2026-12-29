# syntax=docker/dockerfile:1
# Phase 6B (ADR 0048): single multi-stage image. A Node build stage exports the
# static frontend (.dist); the Python runtime serves Django API + static
# frontend on the single published app port and contains no Node runtime.
# Base image hygiene (Phase 3A/6B, S36): Debian 13 (trixie) tags verified
# available and digest-pinned; re-measure with Trivy before changing bases or
# allowlist rows.
FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS frontend-build
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# U1-T7: the route-less design gallery is compiled only when an e2e build
# passes NEXT_PUBLIC_DESIGN_GALLERY=1; production defaults to 0.
ARG NEXT_PUBLIC_DESIGN_GALLERY=0
ENV NEXT_TELEMETRY_DISABLED=1
ENV NEXT_PUBLIC_DESIGN_GALLERY=${NEXT_PUBLIC_DESIGN_GALLERY}
# next build -> generate-routes -> inject nonce placeholders -> prepare .dist
RUN npm run build

FROM python:3.14.11-slim-trixie@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS base
ARG APP_VERSION=v1.0.0-rc5
ARG APP_REVISION=unknown
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
LABEL org.opencontainers.image.title="renovation-manager-app" \
      org.opencontainers.image.description="Renovation Manager Django API, workers and static frontend" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${APP_REVISION}" \
      org.opencontainers.image.source="https://github.com/Gekko47/renovation-manager" \
      org.opencontainers.image.licenses="AGPL-3.0-only"
# Apply Debian security updates not yet baked into the pinned base tag.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
RUN groupadd -r -g 10001 app && useradd -r -g app -u 10001 app

FROM base AS python-builder
# Keep the build-tool pin aligned with Makefile/CI (uv 0.14.0, digest-pinned).
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /uvx /bin/
COPY backend/pyproject.toml backend/uv.lock ./
# A Python that does not match requires-python stops the build here; a downloaded
# interpreter would not exist in the runtime stage.
ENV UV_PYTHON_DOWNLOADS=never
RUN uv sync --frozen --no-dev --no-install-project

FROM base AS runtime
# Phase 4A (ADR 0045): matching PostgreSQL 18 client tools for in-container
# backup_bundle/backup_verify/restore_bundle. Debian 13 trixie ships 17, so they
# come from the PostgreSQL project's apt repository, with its signing key pinned
# by checksum (ADR 0074). Installed before USER app; runtime stays non-root.
# No ADD flags: `--checksum` and `--chmod` fail without BuildKit.
ADD https://www.postgresql.org/media/keys/ACCC4CF8.asc /usr/share/keyrings/pgdg.asc
RUN echo "0144068502a1eddd2a0280ede10ef607d1ec592ce819940991203941564e8e76  /usr/share/keyrings/pgdg.asc" \
        | sha256sum -c - \
    && chmod 644 /usr/share/keyrings/pgdg.asc \
    && . /etc/os-release \
    && echo "deb [signed-by=/usr/share/keyrings/pgdg.asc] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-client-18 \
    && dpkg --purge --force-depends \
        postgresql-client-common perl perl-modules-5.40 libperl5.40 \
    && rm -rf /var/lib/apt/lists/*
# Debian's /usr/bin/pg_dump is a Perl wrapper. Use PostgreSQL's own programs, so
# that the image needs no Perl beyond Debian's minimal perl-base.
ENV PATH="/usr/lib/postgresql/18/bin:$PATH"
RUN pg_dump --version && pg_restore --version && psql --version
COPY --from=python-builder /app/.venv /app/.venv
COPY LICENSE ./LICENSE
COPY backend/config ./config
COPY backend/apps ./apps
COPY backend/manage.py ./
COPY backend/entrypoint.sh ./entrypoint.sh
COPY backend/gunicorn.conf.py ./gunicorn.conf.py
COPY backend/runner.py ./runner.py
COPY backend/healthcheck.py ./healthcheck.py
# Static frontend export: static/ (WhiteNoise), templates/ (nonce
# substitution), rsc/ (client navigation payloads), routes.json manifest.
COPY --from=frontend-build /frontend/.dist /app/frontend-dist
ENV PATH="/app/.venv/bin:$PATH" HOME=/tmp FRONTEND_DIST_DIR=/app/frontend-dist
# A plain `docker run` or a short compose file gets the production app: without
# these the image would start in development mode. Compose overlays and the
# importer service override them.
ENV APP_ENV=production \
    APP_SERVICE_ROLE=app \
    DJANGO_SETTINGS_MODULE=config.settings.production \
    RUN_BOOTSTRAP=true \
    DATA_DIR=/data \
    MEDIA_ROOT=/data/media \
    DB_STATEMENT_TIMEOUT_MS=60000
# Runtime image must never contain Node/npm or pip tooling.
RUN chmod +x ./entrypoint.sh \
    && mkdir -p /data/media /data/backups /data/secrets \
    && chmod 700 /data/secrets /data/backups \
    && chown -R app:app /app /data \
    && rm -rf /usr/local/lib/python3.14/site-packages/pip \
        /usr/local/lib/python3.14/site-packages/pip-*.dist-info \
        /usr/local/lib/python3.14/ensurepip \
        /usr/local/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip3.14 \
    && if command -v node >/dev/null 2>&1 || command -v npm >/dev/null 2>&1; then \
         echo "runtime image must not contain node/npm" >&2; exit 1; \
       fi
# The file system is read-only at run time, so Python cannot keep what it compiles.
# Without this, every start compiles the app and the standard library again.
RUN python -m compileall -q /usr/local/lib/python3.14 /app/apps /app/config /app/*.py
USER app
EXPOSE 8000
# Same check as the `app` service in compose.yaml: web readiness and the worker.
HEALTHCHECK --interval=30s --timeout=10s --start-period=90s --retries=3 \
    CMD python healthcheck.py default 900 http://localhost:8000/api/v1/health/ready
# S23 (ADR 0029) + ADR 0044/0048/0050: production processes fail closed before
# exec'ing the command; RUN_BOOTSTRAP=true on app runs preflight + bootstrap
# once before the combined web/worker runner starts both children.
ENTRYPOINT ["/app/entrypoint.sh"]
# Phase 7 (ADR 0050, S39): fail-together non-root runner starts Gunicorn
# (gunicorn.conf.py: gthread, timeouts, request limits, /dev/shm tmpdir) and the
# Procrastinate `default` worker as children. The importer service overrides the
# command with `manage.py worker --queue imports`.
CMD ["python", "runner.py"]
