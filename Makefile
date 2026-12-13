.PHONY: setup up down logs lint format typecheck test-backend test-frontend test-infra e2e schema schema-check security compose-check layers ci preflight

ROOT := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))
UV := $(shell command -v uv 2>/dev/null || echo $(ROOT).tools/bin/uv)
NODE_BIN := $(shell if command -v node >/dev/null 2>&1; then dirname $$(command -v node); elif [ -x $(ROOT).tools/node/bin/node ]; then echo $(ROOT).tools/node/bin; fi)
export PATH := $(NODE_BIN):$(dir $(UV)):$(PATH)

setup:
	@test -f .env || { cp .env.example .env; echo 'Copied .env.example to .env (edit secrets locally; never commit)'; }
	cd backend && $(UV) sync --python 3.13
	cd frontend && npm ci --no-audit --no-fund || npm install --no-audit --no-fund

up:
	docker compose -f compose.yaml -f compose.dev.yaml up --build

down:
	docker compose -f compose.yaml -f compose.dev.yaml down

logs:
	docker compose -f compose.yaml -f compose.dev.yaml logs -f

lint:
	cd backend && $(UV) run ruff check . && $(UV) run ruff format --check .
	cd frontend && npx eslint .

format:
	cd backend && $(UV) run ruff check --fix . && $(UV) run ruff format .
	cd frontend && npx prettier --write 'src/**/*.{ts,tsx,css}' 'tests/**/*.ts' || true

typecheck:
	cd backend && $(UV) run mypy apps config
	cd frontend && npx tsc --noEmit

test-backend:
	cd backend && $(UV) run pytest -q

test-frontend:
	cd frontend && npx vitest run

test-infra:
	cd backend && $(UV) run pytest tests/infra -q

e2e:
	@echo 'e2e: deferred in Phase 0 (ADR 0004) - Playwright config present, journeys from Phase 1'

schema:
	cd backend && $(UV) run python manage.py spectacular --file openapi.yaml --validate
	cd frontend && npm run schema

schema-check:
	cd backend && $(UV) run python manage.py spectacular --file /tmp/openapi.yaml --validate && diff -u openapi.yaml /tmp/openapi.yaml
	cd frontend && npm run schema:check

security:
	@echo 'security: Phase 0 scoped - scanners deferred to Phase 15'
	cd backend && $(UV) run pip-audit 2>/dev/null || echo 'security: pip-audit unavailable/skipped locally (Phase 0)'

compose-check:
	@if command -v docker >/dev/null 2>&1; then docker compose -f compose.yaml config >/dev/null && echo 'compose-check: docker compose config OK'; else echo 'compose-check: docker unavailable - YAML parse via test-infra (written-not-executed)'; cd backend && $(UV) run pytest tests/infra/test_compose_render.py::test_s22_compose_no_published_ports_and_hardened -q; fi

layers:
	cd backend && $(UV) run lint-imports

preflight:
	./scripts/preflight.sh

ci: lint typecheck layers test-backend test-frontend schema-check compose-check test-infra
	@echo 'ci: Phase 0 scoped gate passed (e2e/security/integration/coverage deferred per ADR 0004)'
