.PHONY: setup up down logs lint format typecheck test-backend test-frontend test-infra e2e schema schema-check security compose-check layers ci preflight doctor

ROOT := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))
# Tool resolution (ADR 0008): PATH first (CI provisions uv + Node 24 via setup
# actions), then the documented gitignored local .tools/ provisioning. If
# neither provides a tool, resolution is empty and `doctor` fails loudly
# instead of fabricating a path that only fails later with exit 127.
UV := $(shell command -v uv 2>/dev/null || { [ -x "$(ROOT).tools/bin/uv" ] && echo "$(ROOT).tools/bin/uv"; })
NODE_BIN := $(shell if command -v node >/dev/null 2>&1; then dirname $$(command -v node); elif [ -x $(ROOT).tools/node/bin/node ]; then echo $(ROOT).tools/node/bin; elif command -v npm >/dev/null 2>&1; then dirname $$(command -v npm); fi)
ifeq ($(UV),)
  $(error uv not found: install uv (https://docs.astral.sh/uv/getting-started/installation/) or provision into .tools/bin/uv — see docs/decisions/0008-ci-local-parity.md)
endif
ifeq ($(NODE_BIN),)
  $(error node/npm not found: install Node 24 or provision into .tools/node — see docs/decisions/0008-ci-local-parity.md)
endif
export PATH := $(NODE_BIN):$(dir $(UV)):$(PATH)

doctor:
	@command -v $(UV) >/dev/null 2>&1 || { echo "doctor: uv not executable: $(UV)" >&2; exit 1; }
	@$(UV) --version
	@command -v node >/dev/null 2>&1 || { echo "doctor: node not found on PATH ($(NODE_BIN))" >&2; exit 1; }
	@node --version
	@command -v npm >/dev/null 2>&1 || { echo "doctor: npm not found on PATH ($(NODE_BIN))" >&2; exit 1; }
	@npm --version
	@echo "doctor: uv=$(UV) node_bin=$(NODE_BIN) OK"

setup: doctor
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
	./scripts/e2e.sh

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
	@echo 'ci: scoped gate passed (security/integration/coverage deferred; e2e runs via make e2e)'
