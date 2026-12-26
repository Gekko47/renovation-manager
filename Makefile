.PHONY: setup up down logs lint format typecheck test-backend test-frontend test-infra test-db-up check-ui-tokens coverage-backend coverage-backend-paths frontend-build e2e e2e-deps schema schema-check security security-tools security-verify check-egress-isolation build-images compose-check layers check-register check-production migrations-check migrate seed-demo test-integration test-queue test-s24 test-phase4 test-phase5 test-phase6 test-phase7 test-phase8 backup restore-test install-pg-client-17 backup-bundle backup-verify backup-status backup-prune restore-bundle maintenance-mode apply-import-retention finalize-pending-assets export-audit ci-backup-restore-container ci preflight doctor prod-boot release-validate release-login release-build release-scan release-push release-sign release-verify release-compose release-upload release-dry-run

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
BACKUP_DIR ?= $(ROOT)backups
# PostgreSQL-only local test database (ADR 0041 decision 4). Pinned to the
# same image/version as CI and Compose. Test settings fail closed unless
# DATABASE_URL is a PostgreSQL URL; test targets default to TEST_DATABASE_URL.
TEST_DB_CONTAINER ?= renovation-test-db
TEST_DB_PORT ?= 55432
TEST_DB_NAME ?= renovation_test
TEST_DB_USER ?= postgres
TEST_DB_PASSWORD ?= postgres
TEST_DATABASE_URL ?= postgres://$(TEST_DB_USER):$(TEST_DB_PASSWORD)@127.0.0.1:$(TEST_DB_PORT)/$(TEST_DB_NAME)
TEST_ENV = DATABASE_URL="$${DATABASE_URL:-$(TEST_DATABASE_URL)}"

doctor:
	@command -v $(UV) >/dev/null 2>&1 || { echo "doctor: uv not executable: $(UV)" >&2; exit 1; }
	@$(UV) --version
	@command -v node >/dev/null 2>&1 || { echo "doctor: node not found on PATH ($(NODE_BIN))" >&2; exit 1; }
	@node --version
	@command -v npm >/dev/null 2>&1 || { echo "doctor: npm not found on PATH ($(NODE_BIN))" >&2; exit 1; }
	@npm --version
	@echo "doctor: uv=$(UV) node_bin=$(NODE_BIN) OK"

setup: doctor
	@test -f .env || { cp .env.dev.example .env; echo 'Copied .env.dev.example to .env (edit secrets locally; never commit)'; }
	cd backend && $(UV) sync --frozen --python 3.13
	cd frontend && npm ci --no-audit --no-fund

frontend-build:
	cd frontend && npm run build

# Phase 6 (ADR 0048): dev stack serves the exported static frontend from Django
# (single origin); build frontend/.dist before starting compose.dev.yaml.
up: frontend-build
	docker compose -f compose.yaml -f compose.build.yaml -f compose.dev.yaml up --build

down:
	docker compose -f compose.yaml -f compose.build.yaml -f compose.dev.yaml down

logs:
	docker compose -f compose.yaml -f compose.build.yaml -f compose.dev.yaml logs -f

lint:
	cd backend && $(UV) run ruff check . && $(UV) run ruff format --check .
	cd frontend && npx eslint .

format:
	cd backend && $(UV) run ruff check --fix . && $(UV) run ruff format .
	cd frontend && npx prettier --write 'src/**/*.{ts,tsx,css}' 'tests/**/*.ts' || true

typecheck:
	cd backend && $(TEST_ENV) $(UV) run mypy apps config
	cd frontend && npx tsc --noEmit

test-backend: coverage-backend

coverage-backend:
	cd backend && $(TEST_ENV) $(UV) run pytest -q --cov --cov-report=term-missing --cov-report=xml --cov-report=json
	$(MAKE) coverage-backend-paths

coverage-backend-paths:
	cd backend && $(UV) run coverage report --fail-under=95 --include='apps/*/services.py,apps/*/selectors.py,apps/*/permissions.py,apps/projects/capabilities.py,apps/projects/scoping.py,apps/projects/checks.py' --show-missing
	# ADR 0028: every required path must match a measured file; a future
	# apps/*/permissions.py module must be measured too (none exists today).
	cd backend && $(UV) run python -c 'import fnmatch, json, pathlib, sys; files = sorted(json.load(open("coverage.json"))["files"]); patterns = ["apps/*/services.py", "apps/*/selectors.py", "apps/projects/capabilities.py", "apps/projects/scoping.py", "apps/projects/checks.py"]; patterns += ["apps/*/permissions.py"] if list(pathlib.Path("apps").glob("*/permissions.py")) else []; counts = {p: sum(1 for f in files if fnmatch.fnmatch(f, p)) for p in patterns}; print("coverage-backend-paths: measured files per required pattern:", counts); missing = [p for p, n in counts.items() if n == 0]; print("coverage-backend-paths: MISSING measured files for:", missing) if missing else None; sys.exit(1 if missing else 0)'

test-frontend:
	cd frontend && npm run test:coverage

# U1-T6 guardrail: raw Tailwind colour classes outside the semantic token layer.
check-ui-tokens:
	cd frontend && node scripts/check-ui-tokens.mjs

test-db-up:
	@set -eu; \
	if ! command -v docker >/dev/null 2>&1; then \
		echo 'test-db-up: docker is required to start the local PostgreSQL test database' >&2; exit 1; \
	fi; \
	if ! docker info >/dev/null 2>&1; then \
		echo 'test-db-up: Docker daemon is not available' >&2; exit 1; \
	fi; \
	container="$(TEST_DB_CONTAINER)"; \
	if docker inspect "$$container" >/dev/null 2>&1; then \
		if [ "$$(docker inspect -f '{{.State.Running}}' "$$container")" != "true" ]; then \
			echo "test-db-up: starting existing container $$container"; \
			docker start "$$container" >/dev/null; \
		else \
			echo "test-db-up: container $$container already running"; \
		fi; \
	else \
		echo "test-db-up: creating pinned PostgreSQL container $$container (postgres:17.4-alpine)"; \
		docker run -d --name "$$container" \
			-e POSTGRES_USER="$(TEST_DB_USER)" \
			-e POSTGRES_PASSWORD="$(TEST_DB_PASSWORD)" \
			-e POSTGRES_DB="$(TEST_DB_NAME)" \
			-p "127.0.0.1:$(TEST_DB_PORT):5432" \
			--health-cmd "pg_isready -U $(TEST_DB_USER) -d $(TEST_DB_NAME)" \
			--health-interval 2s --health-timeout 3s --health-retries 30 \
			postgres:17.4-alpine >/dev/null; \
	fi; \
	i=0; \
	while [ "$$i" -lt 60 ]; do \
		status="$$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$$container" 2>/dev/null || echo missing)"; \
		if [ "$$status" = "healthy" ]; then \
			echo "test-db-up: ready (DATABASE_URL=$(TEST_DATABASE_URL))"; \
			exit 0; \
		fi; \
		if [ "$$status" = "unhealthy" ] || [ "$$status" = "missing" ]; then \
			echo "test-db-up: PostgreSQL container failed to become healthy (status=$$status)" >&2; \
			docker logs --tail=50 "$$container" >&2 || true; \
			exit 1; \
		fi; \
		i=$$((i + 1)); \
		sleep 1; \
	done; \
	echo "test-db-up: timed out waiting for PostgreSQL container $$container" >&2; \
	docker logs --tail=50 "$$container" >&2 || true; \
	exit 1

test-infra:
	cd backend && $(TEST_ENV) $(UV) run pytest tests/infra -q

e2e:
	./scripts/e2e.sh

# Playwright browser + OS dependency provisioning (CI and fresh-clone run this
# before `make e2e`; ADR 0034, ADR 0038). The Chromium download is always
# non-root and failures are never masked. `playwright install --with-deps`
# unconditionally escalates via sudo/apt-get, so OS packages are installed with
# `install-deps` only when the dry-run reports missing packages and root or
# non-interactive sudo is available (CI runners have passwordless sudo). On a
# local host without elevation (or inside a sandbox without sudo/su), print the
# manual command instead of hanging on a password prompt; Playwright still
# validates required shared libraries when launching Chromium, so a genuinely
# missing library fails `make e2e` closed.
e2e-deps:
	cd frontend && npx playwright install chromium
	@set -eu; \
	if (cd frontend && npx playwright install-deps --dry-run chromium >/dev/null 2>&1); then \
		echo 'e2e-deps: Playwright OS dependencies already present'; \
	elif [ "$$(id -u)" = "0" ] || { command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; }; then \
		echo 'e2e-deps: installing Playwright OS dependencies'; \
		cd frontend && npx playwright install-deps chromium; \
	elif { command -v sudo >/dev/null 2>&1 || command -v su >/dev/null 2>&1; } && [ -t 0 ] && [ -t 1 ]; then \
		echo 'e2e-deps: installing Playwright OS dependencies (may prompt for sudo)'; \
		cd frontend && npx playwright install-deps chromium; \
	else \
		echo 'e2e-deps: WARNING: Playwright OS dependency dry-run was unavailable or reported missing packages,' >&2; \
		echo 'e2e-deps: but non-interactive root elevation is unavailable; skipping apt-get.' >&2; \
		echo 'e2e-deps: Playwright still fails at launch if required libraries are missing.' >&2; \
		echo 'e2e-deps: Install manually with: (cd frontend && sudo npx playwright install-deps chromium)' >&2; \
	fi

build-images:
	docker build --build-arg APP_VERSION="$${APP_VERSION:-v1.0.0-rc2}" -t renovation-app:ci .

# Integer limits in the schema follow the configured database, so both targets
# ignore the caller's and always use the settings default, as CI does.
SCHEMA_ENV := env -u DATABASE_URL -u DJANGO_SETTINGS_MODULE

schema:
	cd backend && $(SCHEMA_ENV) $(UV) run python manage.py spectacular --file openapi.yaml --validate
	cd frontend && npm run schema

schema-check:
	cd backend && $(SCHEMA_ENV) $(UV) run python manage.py spectacular --file /tmp/openapi.yaml --validate && diff -u openapi.yaml /tmp/openapi.yaml
	cd frontend && npm run schema:check

check-register:
	python3 scripts/check_register.py

migrations-check:
	cd backend && $(UV) run python manage.py makemigrations --check --dry-run

migrate:
	cd backend && $(UV) run python manage.py migrate --noinput

seed-demo:
	@set -eu; \
	if [ -n "$${MEDIA_ROOT:-}" ]; then mkdir -p "$${MEDIA_ROOT}"; fi; \
	cd backend && $(UV) run python manage.py seed_demo

# Real PostgreSQL integration coverage (plan 12.4/13): the integration-marked
# ClamAV EICAR test plus the PostgreSQL row-lock concurrency tests. CI supplies
# real PostgreSQL; optional ClamAV is verified in its separate CI job (ADR 0042).
test-integration:
	cd backend && $(TEST_ENV) $(UV) run pytest -q -m integration
	cd backend && $(TEST_ENV) $(UV) run pytest -q -k "test_s16_"

# Phase 5 queue/cache integration coverage (ADR 0046): real PostgreSQL queue
# schema/isolation/eager/retry/heartbeat tests and S42 DatabaseCache/throttle
# concurrency tests. CI runs this after test-integration in the integration job.
test-queue:
	cd backend && $(TEST_ENV) $(UV) run pytest -q tests/queue tests/security/test_s42_database_cache.py

# Phase 5 targeted suites (tasks/token/heartbeat/health/cache + S23/S26/S27/S45).
test-phase5:
	cd backend && $(TEST_ENV) $(UV) run pytest -q tests/queue tests/security/test_s42_database_cache.py tests/security/test_s23_production_startup.py tests/security/test_s26_url_import.py tests/security/test_s27_trusted_proxy.py tests/security/test_s45_backup_retention.py apps/accounts/tests/test_password_reset.py apps/projects/tests/test_invitations.py apps/core/tests/test_health_and_envelope.py tests/infra/test_throttle_settings.py tests/infra/test_compose_render.py

# Phase 6 targeted suites (SPA serving/CSP nonce S37, single-origin S20,
# server hardening S38, health aliases).
test-phase6:
	cd backend && $(TEST_ENV) $(UV) run pytest -q tests/security/test_phase6_spa.py tests/security/test_phase6_s38_server_hardening.py apps/core/tests/test_health_and_envelope.py

# Phase 7 targeted suites (fail-together runner S39, importer isolation S40,
# combined health/Compose posture and compatibility aliases).
test-phase7:
	cd backend && $(TEST_ENV) $(UV) run pytest -q tests/security/test_phase7_s39_runner.py tests/security/test_phase7_s40_importer_isolation.py tests/security/test_s23_production_startup.py tests/security/test_s34_local_mode_network.py tests/security/test_phase6_s38_server_hardening.py tests/security/test_s24_backup_restore.py tests/infra/test_compose_render.py tests/infra/test_check_register.py apps/core/tests/test_health_and_envelope.py -k 'not real_postgres'

# Phase 8 targeted suites (S41 egress isolation, final register S01-S45,
# consolidated security verification wiring and release-candidate posture).
test-phase8:
	cd backend && $(TEST_ENV) $(UV) run pytest -q tests/security/test_s41_egress_isolation.py tests/infra/test_check_register.py tests/infra/test_compose_render.py tests/security/test_phase7_s39_runner.py tests/security/test_phase7_s40_importer_isolation.py -k 'not real_postgres'

# Consolidated security verification (Phase 8, 8.2, ADR 0051): cross-cutting
# security suites, register, optional runtime inspect/report/signature checks.
security-verify:
	./scripts/security_verify.sh

# Operator-run network egress isolation check (Phase 8, S41, ADR 0051).
# Requires explicit --confirm (or EGRESS_CHECK_CONFIRM=1); --dry-run prints the
# planned throwaway network/container commands. App SSRF checks remain primary.
check-egress-isolation:
	./scripts/check-egress-isolation.sh $(ARGS)

# S24 backup/restore suite; in CI with S24_REAL_POSTGRES_RESTORE=1 this runs
# the live PostgreSQL backup -> scratch-restore -> verify_restore test too.
test-s24:
	cd backend && $(TEST_ENV) $(UV) run pytest -q tests/security/test_s24_backup_restore.py

# Phase 4 targeted suites (S43/S44/S45 + D-32 ImportJob retention).
test-phase4:
	cd backend && $(TEST_ENV) $(UV) run pytest -q tests/security/test_s43_backup_restore_container.py tests/security/test_s44_backup_secret.py tests/security/test_s45_backup_retention.py apps/imports/tests/test_retention.py tests/test_verify_restore.py

# Phase 4A/4B in-container management-command wrappers (ADR 0045).
backup-bundle:
	cd backend && $(UV) run python manage.py backup_bundle $(ARGS)

backup-verify:
	cd backend && $(UV) run python manage.py backup_verify $(ARGS)

backup-status:
	cd backend && $(UV) run python manage.py backup_status

backup-prune:
	cd backend && $(UV) run python manage.py backup_prune $(ARGS)

restore-bundle:
	cd backend && $(UV) run python manage.py restore_bundle $(ARGS)

maintenance-mode:
	cd backend && $(UV) run python manage.py maintenance_mode $(ARGS)

apply-import-retention:
	cd backend && $(UV) run python manage.py apply_import_job_retention

finalize-pending-assets:
	cd backend && $(UV) run python manage.py finalize_pending_assets $(ARGS)

export-audit:
	cd backend && $(UV) run python manage.py export_audit $(ARGS)

# In-container backup -> fresh scratch DB/media/secret restore verification
# (row counts/media checksums/audit triggers/secret opt-in). CI backup-restore job.
ci-backup-restore-container:
	./scripts/in_container_backup_restore_test.sh

# Backup/restore entry points (plan 12.2/14.1, ADR 0030). The scripts export
# their own connection details; the backend venv python runs manage.py commands
# from any working directory. BACKUP_DIR defaults to <repo>/backups (ignored).
backup:
	@set -eu; \
	if [ ! -x "$(ROOT)backend/.venv/bin/python" ]; then \
		echo 'backup: backend/.venv missing; run make setup first' >&2; exit 1; \
	fi; \
	export PYTHON_BIN="$${PYTHON_BIN:-$(ROOT)backend/.venv/bin/python}"; \
	export BACKUP_DIR="$(BACKUP_DIR)"; \
	./scripts/backup.sh

restore-test:
	@set -eu; \
	if [ ! -x "$(ROOT)backend/.venv/bin/python" ]; then \
		echo 'restore-test: backend/.venv missing; run make setup first' >&2; exit 1; \
	fi; \
	export PYTHON_BIN="$${PYTHON_BIN:-$(ROOT)backend/.venv/bin/python}"; \
	export BACKUP_DIR="$(BACKUP_DIR)"; \
	./scripts/restore_test.sh $(RESTORE_TEST_ARGS)

# Installs PostgreSQL 17 client tools matching the compose/db service image
# (postgres:17.4-alpine) on Ubuntu runners; used by the CI backup/restore job.
install-pg-client-17:
	@set -eu; \
	if command -v pg_dump >/dev/null 2>&1 && pg_dump --version | grep -q ' 17\.'; then \
		echo 'install-pg-client-17: PostgreSQL 17 client already installed'; exit 0; \
	fi; \
	sudo install -d -m 0755 /usr/share/postgresql-common/pgdg; \
	sudo curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc; \
	codename="$$(. /etc/os-release && echo "$$VERSION_CODENAME")"; \
	echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt $$codename-pgdg main" | sudo tee /etc/apt/sources.list.d/pgdg.list >/dev/null; \
	sudo apt-get update -qq; \
	sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends postgresql-client-17; \
	pg_dump --version; pg_restore --version; psql --version

# ADR 0042: exercise both accepted production scan modes. SCAN_BACKEND=none
# passes without a scanner; SCAN_BACKEND=clamav passes only with an explicit
# non-default CLAMAV_HOST. eicar_stub/empty/unknown and clamav without an
# explicit host fail E011 (asserted in test_s23_production_startup.py).
check-production:
	@set -eu; \
	tmpdir=$$(mktemp -d); \
	trap 'rm -rf "$$tmpdir"' EXIT HUP INT TERM; \
	touch "$$tmpdir/.renovation-media-ok"; \
	secret_file="$$tmpdir/secret_key"; \
	printf '%s' 'ci-only-synthetic-key-0123456789abcdef0123456789abcdef0123456789abcdef' > "$$secret_file"; \
	chmod 600 "$$secret_file"; \
	cd backend; \
	env -i PATH="$$PATH" HOME="$$HOME" \
		APP_ENV=production \
		DJANGO_SETTINGS_MODULE=config.settings.production \
		APP_BIND=127.0.0.1 \
		APP_PORT=8080 \
		ALLOW_DIRECT_EXPOSURE=false \
		ALLOW_INSECURE_HTTP=false \
		TRUSTED_PROXY_CIDRS= \
		DEBUG=false \
		DJANGO_SECRET_KEY='ci-only-synthetic-key-0123456789abcdef0123456789abcdef0123456789abcdef' \
		DJANGO_ALLOWED_HOSTS='example.invalid' \
		PUBLIC_APP_URL='https://example.invalid' \
		CSRF_TRUSTED_ORIGINS='https://example.invalid' \
		DATABASE_URL='postgres://ci:ci@db.invalid:5432/ci' \
		MEDIA_ROOT="$$tmpdir" \
		DATA_DIR="$$tmpdir" \
		MEDIA_MIN_FREE_MB=0 \
		SCAN_BACKEND=none \
		ENABLE_HSTS=false \
		FEATURE_URL_IMPORT=false \
		$(UV) run python manage.py check --tag production --fail-level ERROR; \
	env -i PATH="$$PATH" HOME="$$HOME" \
		APP_ENV=production \
		DJANGO_SETTINGS_MODULE=config.settings.production \
		APP_BIND=127.0.0.1 \
		APP_PORT=8080 \
		ALLOW_DIRECT_EXPOSURE=false \
		ALLOW_INSECURE_HTTP=false \
		TRUSTED_PROXY_CIDRS= \
		DEBUG=false \
		DJANGO_SECRET_KEY='ci-only-synthetic-key-0123456789abcdef0123456789abcdef0123456789abcdef' \
		DJANGO_ALLOWED_HOSTS='example.invalid' \
		PUBLIC_APP_URL='https://example.invalid' \
		CSRF_TRUSTED_ORIGINS='https://example.invalid' \
		DATABASE_URL='postgres://ci:ci@db.invalid:5432/ci' \
		MEDIA_ROOT="$$tmpdir" \
		DATA_DIR="$$tmpdir" \
		MEDIA_MIN_FREE_MB=0 \
		SCAN_BACKEND=clamav \
		CLAMAV_HOST='scanner.invalid' \
		ENABLE_HSTS=false \
		FEATURE_URL_IMPORT=false \
		$(UV) run python manage.py check --tag production --fail-level ERROR; \
	env -i PATH="$$PATH" HOME="$$HOME" \
		APP_ENV=production \
		DJANGO_SETTINGS_MODULE=config.settings.production \
		APP_BIND=127.0.0.1 \
		APP_PORT=8080 \
		ALLOW_DIRECT_EXPOSURE=false \
		ALLOW_INSECURE_HTTP=false \
		TRUSTED_PROXY_CIDRS= \
		DEBUG=false \
		DJANGO_SECRET_KEY='ci-only-synthetic-key-0123456789abcdef0123456789abcdef0123456789abcdef' \
		DJANGO_ALLOWED_HOSTS='example.invalid' \
		PUBLIC_APP_URL='https://example.invalid' \
		CSRF_TRUSTED_ORIGINS='https://example.invalid' \
		DATABASE_URL='postgres://ci:ci@db.invalid:5432/ci' \
		MEDIA_ROOT="$$tmpdir" \
		DATA_DIR="$$tmpdir" \
		MEDIA_MIN_FREE_MB=0 \
		SCAN_BACKEND=clamav \
		CLAMAV_HOST='scanner.invalid' \
		ENABLE_HSTS=false \
		FEATURE_URL_IMPORT=false \
		$(UV) run python manage.py check --deploy --fail-level ERROR; \
	env -i PATH="$$PATH" HOME="$$HOME" \
		APP_ENV=production \
		DJANGO_SETTINGS_MODULE=config.settings.production \
		APP_BIND=127.0.0.1 \
		APP_PORT=8080 \
		ALLOW_DIRECT_EXPOSURE=false \
		ALLOW_INSECURE_HTTP=false \
		TRUSTED_PROXY_CIDRS= \
		DEBUG=false \
		DJANGO_SECRET_KEY_FILE="$$secret_file" \
		DJANGO_ALLOWED_HOSTS='example.invalid' \
		PUBLIC_APP_URL='https://example.invalid' \
		CSRF_TRUSTED_ORIGINS='https://example.invalid' \
		DATABASE_URL='postgres://ci:ci@db.invalid:5432/ci' \
		MEDIA_ROOT="$$tmpdir" \
		DATA_DIR="$$tmpdir" \
		MEDIA_MIN_FREE_MB=0 \
		SCAN_BACKEND=none \
		ENABLE_HSTS=false \
		FEATURE_URL_IMPORT=false \
		$(UV) run python manage.py check --tag production --fail-level ERROR; \
	env -i PATH="$$PATH" HOME="$$HOME" \
		APP_ENV=production \
		DJANGO_SETTINGS_MODULE=config.settings.production \
		APP_BIND=127.0.0.1 \
		APP_PORT=18080 \
		ALLOW_DIRECT_EXPOSURE=false \
		ALLOW_INSECURE_HTTP=true \
		TRUSTED_PROXY_CIDRS= \
		DEBUG=false \
		DJANGO_SECRET_KEY_FILE="$$secret_file" \
		DJANGO_ALLOWED_HOSTS='localhost,127.0.0.1' \
		PUBLIC_APP_URL='http://localhost:18080' \
		TRUSTED_ORIGINS='http://localhost:18080' \
		CSRF_TRUSTED_ORIGINS='http://localhost:18080' \
		DATABASE_URL='postgres://ci:ci@db.invalid:5432/ci' \
		MEDIA_ROOT="$$tmpdir" \
		DATA_DIR="$$tmpdir" \
		MEDIA_MIN_FREE_MB=0 \
		SCAN_BACKEND=none \
		ENABLE_HSTS=false \
		FEATURE_URL_IMPORT=false \
		$(UV) run python manage.py check --tag production --fail-level ERROR

# Pinned scanner provisioning (ADR 0032): standalone binaries with SHA-256
# verification plus Semgrep in a pinned uv tool environment. CI runs this in
# the security job before `make security`; `make security` itself never
# downloads scanners and skips missing tools only outside CI.
security-tools:
	@set -eu; \
	bindir="$(ROOT).tools/security/bin"; \
	tmpdir=$$(mktemp -d); \
	trap 'rm -rf "$$tmpdir"' EXIT HUP INT TERM; \
	mkdir -p "$$bindir"; \
	if [ "$$(uname -s)" != "Linux" ] || [ "$$(uname -m)" != "x86_64" ]; then \
		echo "security-tools: pinned binaries require Linux x86_64 (found $$(uname -s) $$(uname -m))" >&2; exit 1; \
	fi; \
	if [ ! -x "$$bindir/gitleaks" ] || [ "$$("$$bindir/gitleaks" version 2>/dev/null | head -n 1 | tr -d '\r')" != "8.30.1" ]; then \
		echo 'security-tools: installing gitleaks 8.30.1'; \
		curl -fsSL -o "$$tmpdir/gitleaks.tar.gz" "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz"; \
		printf '%s  %s\n' '551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb' "$$tmpdir/gitleaks.tar.gz" | sha256sum -c -; \
		tar -xzf "$$tmpdir/gitleaks.tar.gz" -C "$$tmpdir" gitleaks; \
		install -m 0755 "$$tmpdir/gitleaks" "$$bindir/gitleaks"; \
	fi; \
	if [ ! -x "$$bindir/trivy" ] || ! "$$bindir/trivy" --version 2>/dev/null | head -n 1 | grep -q '0\.77\.0'; then \
		echo 'security-tools: installing trivy 0.77.0'; \
		curl -fsSL -o "$$tmpdir/trivy.tar.gz" "https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz"; \
		printf '%s  %s\n' 'c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6' "$$tmpdir/trivy.tar.gz" | sha256sum -c -; \
		tar -xzf "$$tmpdir/trivy.tar.gz" -C "$$tmpdir" trivy; \
		install -m 0755 "$$tmpdir/trivy" "$$bindir/trivy"; \
	fi; \
	if [ ! -x "$$bindir/semgrep" ] || [ "$$("$$bindir/semgrep" --version 2>/dev/null | head -n 1 | tr -d '\r')" != "1.189.0" ]; then \
		echo 'security-tools: installing semgrep 1.189.0 (uv tool)'; \
		UV_TOOL_DIR="$(ROOT).tools/security/uv-tools" UV_TOOL_BIN_DIR="$$bindir" "$(UV)" tool install --force --python 3.13 'semgrep==1.189.0'; \
	fi; \
	echo "security-tools: installed into $$bindir"

# Security scanners + allowlist gate + SBOMs (ADR 0032, plan 12.4/15).
security:
	./scripts/security.sh

compose-check:
	@if command -v docker >/dev/null 2>&1; then \
		docker compose -f compose.yaml config >/dev/null && \
		docker compose -f compose.yaml -f compose.build.yaml config >/dev/null && \
		docker compose -f compose.yaml -f compose.build.yaml -f compose.dev.yaml config >/dev/null && \
		docker compose -f compose.yaml -f compose.test.yaml config >/dev/null && \
		docker compose -f compose.yaml -f compose.test.yaml -f compose.e2e.yaml config >/dev/null && \
		docker compose -f compose.yaml -f compose.traefik.yaml config >/dev/null && \
		echo 'compose-check: docker compose config OK'; \
	else \
		echo 'compose-check: docker unavailable - YAML parse via test-infra (written-not-executed)'; \
		cd backend && $(TEST_ENV) $(UV) run pytest tests/infra/test_compose_render.py::test_s22_compose_no_published_ports_and_hardened -q; \
	fi

# Phase 3B prod-boot verification (release compose stack + bootstrap admin +
# forced password change + health/upload/spoof/E013 checks).
prod-boot:
	./scripts/prod_boot.sh

# Phase 3A release wrappers (CI calls Make targets only; D-18/C-07).
release-validate:
	./scripts/release.sh validate

# Authenticate to GHCR without printing the token (reads GHCR_TOKEN/GITHUB_TOKEN
# from env and pipes it to `docker login --password-stdin`).
release-login:
	./scripts/release.sh login

release-build:
	./scripts/release.sh build

release-scan:
	./scripts/release.sh scan

release-push:
	./scripts/release.sh push

release-sign:
	./scripts/release.sh sign

release-verify:
	./scripts/release.sh verify

release-compose:
	./scripts/release.sh render-compose

release-upload:
	./scripts/release.sh upload

release-dry-run:
	./scripts/release.sh dry-run

layers:
	cd backend && $(UV) run lint-imports

preflight:
	./scripts/preflight.sh

ci: lint typecheck layers test-backend test-frontend check-ui-tokens schema-check compose-check check-register check-production migrations-check security
	@echo 'ci: full local gate passed (backend/frontend coverage, token check, register, production checks, migrations-check, security; e2e/integration run via dedicated targets)'
