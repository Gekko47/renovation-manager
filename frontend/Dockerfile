# syntax=docker/dockerfile:1
# Base image hygiene (Phase 3A, S36): Debian 13 (trixie) tags verified available
# for the pinned Node version and digest-pinned below. Re-measure with Trivy
# before changing base images or allowlist rows.
FROM node:24.24.0-trixie-slim@sha256:dba4ec110a0d6a2f5c030319586a231e634325e344b80577e25f9cbf303aa6f7 AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:24.24.0-trixie-slim@sha256:dba4ec110a0d6a2f5c030319586a231e634325e344b80577e25f9cbf303aa6f7 AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

# Dev stage (compose.dev.yaml only): full node_modules so `next dev` exists;
# the runtime stage below is a production standalone image without `next`.
FROM node:24.24.0-trixie-slim@sha256:dba4ec110a0d6a2f5c030319586a231e634325e344b80577e25f9cbf303aa6f7 AS dev
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN mkdir -p /app/.next && chown -R 1000:1000 /app
USER 1000:1000
EXPOSE 3000
CMD ["npm", "run", "dev", "--", "-H", "0.0.0.0"]

FROM node:24.24.0-trixie-slim@sha256:dba4ec110a0d6a2f5c030319586a231e634325e344b80577e25f9cbf303aa6f7 AS runtime
ARG APP_VERSION=v1.0.0-rc2
ARG APP_REVISION=unknown
LABEL org.opencontainers.image.title="renovation-manager-frontend" \
      org.opencontainers.image.description="Renovation Manager web entry point" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${APP_REVISION}" \
      org.opencontainers.image.source="https://example.invalid/renovation-manager" \
      org.opencontainers.image.licenses="Proprietary"
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
# Apply Debian security updates not yet baked into the pinned base tag and drop
# npm/corepack tooling that the standalone runtime image never uses.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
        /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack
RUN groupadd -r app && useradd -r -g app -u 10001 app
COPY --from=builder /app/public ./public
COPY --from=builder --chown=app:app /app/.next/standalone ./
COPY --from=builder --chown=app:app /app/.next/static ./.next/static
USER app
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD node -e "fetch('http://localhost:3000/healthz').then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))"
CMD ["node", "server.js"]
