#!/bin/bash
# Production-compose boot verification (Phase 3B, ADR 0044).
# Builds images, prepares isolated temp data/postgres dirs with the documented
# ownership (10001:10001 / 70:70), starts the release compose.yaml on a loopback
# port under a unique Compose project name, exercises the generated bootstrap
# admin + forced password change, the credential-file lifecycle, health
# endpoints, upload accept/reject, spoof/throttle isolation on the published
# port and the configured proxy chain, the Traefik overlay configuration and
# the E013 non-loopback guard. Never prints generated passwords.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PATH="$ROOT/.tools/security/bin:$ROOT/.tools/node/bin:$ROOT/.tools/bin:$PATH"

PORT="${PROD_BOOT_PORT:-18080}"
ORIGIN="http://127.0.0.1:${PORT}"
VERSION="v1.0.0-rc2-prodboot"
REGISTRY="local-prodboot"
WORKDIR="$(mktemp -d "$ROOT/.prod-boot-XXXXXX")"
DATA_LOCATION="$WORKDIR/data"
DB_DATA_LOCATION="$WORKDIR/postgres"
ENV_FILE="$WORKDIR/prod-boot.env"
COOKIE_JAR="$WORKDIR/cookies.txt"
THROTTLE_JAR="$WORKDIR/throttle-cookies.txt"
PASSWORD_FILE="$WORKDIR/login.json"
NEW_PASSWORD="ProdBoot-New-Password-98765"

PROJECT_SUFFIX="$(basename -- "$WORKDIR")"
PROJECT_SUFFIX="${PROJECT_SUFFIX#.prod-boot-}"
PROJECT_SUFFIX="$(printf '%s' "$PROJECT_SUFFIX" | tr '[:upper:]' '[:lower:]')"
COMPOSE_PROJECT_NAME="prod-boot-${PROJECT_SUFFIX}"
export COMPOSE_PROJECT_NAME

cleanup() {
  local status=$?
  trap - EXIT INT TERM
  if [ -f "$ENV_FILE" ]; then
    docker compose -p "$COMPOSE_PROJECT_NAME" --env-file "$ENV_FILE" \
      -f "$ROOT/compose.yaml" down --remove-orphans >/dev/null 2>&1 || true
  fi
  if [ -d "$WORKDIR" ]; then
    local uid_gid
    uid_gid="$(id -u):$(id -g)"
    chown -R "$uid_gid" "$WORKDIR" 2>/dev/null || \
      (command -v sudo >/dev/null 2>&1 && sudo -n chown -R "$uid_gid" "$WORKDIR" 2>/dev/null) || true
    rm -rf -- "$WORKDIR" 2>/dev/null || \
      (command -v sudo >/dev/null 2>&1 && sudo -n rm -rf -- "$WORKDIR" 2>/dev/null) || true
  fi
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

compose_project_in_use() {
  local label="label=com.docker.compose.project=$COMPOSE_PROJECT_NAME"
  if [ -n "$(docker ps -aq --filter "$label")" ]; then return 0; fi
  if [ -n "$(docker network ls -q --filter "$label")" ]; then return 0; fi
  if [ -n "$(docker volume ls -q --filter "$label")" ]; then return 0; fi
  return 1
}
if compose_project_in_use; then
  echo "prod-boot: ERROR: compose project $COMPOSE_PROJECT_NAME already exists; refusing to reuse it" >&2
  exit 1
fi

log() { printf 'prod-boot: %s\n' "$*"; }

chown_dir() {
  local target="$1" owner="$2"
  if ! chown -R "$owner" "$target" 2>/dev/null; then
    if command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
      sudo chown -R "$owner" "$target"
    else
      echo "prod-boot: ERROR: cannot chown $target to $owner; run: sudo chown -R $owner \"$target\"" >&2
      exit 1
    fi
  fi
}

mkdir -p "$DATA_LOCATION" "$DB_DATA_LOCATION"
chown_dir "$DATA_LOCATION" "10001:10001"
chown_dir "$DB_DATA_LOCATION" "70:70"

log "building images ($VERSION)"
RELEASE_VERSION="$VERSION" RELEASE_REGISTRY="$REGISTRY" ./scripts/release.sh build >/dev/null

cat > "$ENV_FILE" <<EOF
APP_VERSION=$VERSION
APP_ENV=production
PUBLIC_APP_URL=$ORIGIN
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost,backend
CSRF_TRUSTED_ORIGINS=$ORIGIN
TRUSTED_ORIGINS=$ORIGIN
ALLOW_INSECURE_HTTP=true
APP_BIND=127.0.0.1
APP_PORT=$PORT
ALLOW_DIRECT_EXPOSURE=false
BACKEND_TRUSTED_PROXY_CIDRS=172.30.0.0/24
FRONTEND_TRUSTED_PROXY_CIDRS=
PROXY_NETWORK=proxy
PROXY_ROUTER_NAME=renovation-manager
PROXY_HOST=app.example.invalid
PROXY_ENTRYPOINT=websecure
PROXY_CERT_RESOLVER=letsencrypt
TRAEFIK_TRUSTED_PROXY_CIDRS=172.29.0.0/24
DATA_LOCATION=$DATA_LOCATION
DB_DATA_LOCATION=$DB_DATA_LOCATION
POSTGRES_USER=app
POSTGRES_PASSWORD=prod-boot-placeholder-password
POSTGRES_DB=app
BACKEND_IMAGE=$REGISTRY/renovation-backend:$VERSION
FRONTEND_IMAGE=$REGISTRY/renovation-frontend:$VERSION
SCAN_BACKEND=none
CLAMAV_HOST=
ENABLE_HSTS=false
FEATURE_URL_IMPORT=false
EOF

compose() {
  docker compose -p "$COMPOSE_PROJECT_NAME" --env-file "$ENV_FILE" -f "$ROOT/compose.yaml" "$@"
}

log "starting release stack on $ORIGIN (project $COMPOSE_PROJECT_NAME)"
compose up -d --no-build >/dev/null

wait_for_url() {
  local url="$1" deadline=$((SECONDS + 180))
  while [ "$SECONDS" -lt "$deadline" ]; do
    if curl -fsS "$url" >/dev/null 2>&1; then return 0; fi
    sleep 3
  done
  echo "prod-boot: ERROR: timed out waiting for $url" >&2
  compose logs --tail=80 backend frontend >&2 || true
  return 1
}
wait_for_url "$ORIGIN/api/v1/health/live"
curl -fsS "$ORIGIN/api/v1/health/ready" | grep -q '"status":"ok"'
log "health live/ready OK on published origin"

CREDENTIALS="$DATA_LOCATION/secrets/bootstrap/admin-credentials.txt"
if [ ! -f "$CREDENTIALS" ]; then
  echo "prod-boot: ERROR: generated bootstrap credentials file not found at $CREDENTIALS" >&2
  exit 1
fi
file_mode="$(stat -c '%a' "$CREDENTIALS")"
dir_mode="$(stat -c '%a' "$(dirname "$CREDENTIALS")")"
key_mode="$(stat -c '%a' "$DATA_LOCATION/secrets/secret_key")"
[ "$file_mode" = "600" ] || { echo "prod-boot: ERROR: credentials file mode $file_mode != 600" >&2; exit 1; }
[ "$dir_mode" = "700" ] || { echo "prod-boot: ERROR: credentials dir mode $dir_mode != 700" >&2; exit 1; }
[ "$key_mode" = "600" ] || { echo "prod-boot: ERROR: generated secret key mode $key_mode != 600" >&2; exit 1; }
log "generated credentials file (0600/0700) and secret key (0600) present"

ADMIN_EMAIL="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["email"])' "$CREDENTIALS")"
ADMIN_PASSWORD="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["password"])' "$CREDENTIALS")"
export ADMIN_EMAIL ADMIN_PASSWORD

csrf_token_for() {
  local jar="$1"
  curl -sS -c "$jar" -b "$jar" "$ORIGIN/api/v1/auth/csrf/" >/dev/null
  awk '$6 == "csrftoken" {print $7}' "$jar" | tail -n 1
}

csrf_token() {
  csrf_token_for "$COOKIE_JAR"
}

api_post() {
  local path="$1" body="$2" token
  token="$(awk '$6 == "csrftoken" {print $7}' "$COOKIE_JAR" | tail -n 1)"
  curl -sS -o "$WORKDIR/response.json" -w '%{http_code}' -c "$COOKIE_JAR" -b "$COOKIE_JAR" \
    -H "X-CSRFToken: $token" -H "Origin: $ORIGIN" -H "Content-Type: application/json" \
    --data-binary "$body" "$ORIGIN$path"
}

TOKEN="$(csrf_token)"
python3 -c 'import json,os; print(json.dumps({"email": os.environ["ADMIN_EMAIL"], "password": os.environ["ADMIN_PASSWORD"]}))' > "$PASSWORD_FILE"
LOGIN_STATUS="$(api_post /api/v1/auth/login/ "$(cat "$PASSWORD_FILE")")"
rm -f "$PASSWORD_FILE"
[ "$LOGIN_STATUS" = "200" ] || { echo "prod-boot: ERROR: bootstrap admin login returned $LOGIN_STATUS" >&2; exit 1; }
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d.get("must_change_password") is True, "must_change_password not true"' "$WORKDIR/response.json"
log "bootstrap admin logged in with forced password change flag"

TOKEN="$(csrf_token)"
PROJECTS_STATUS="$(curl -sS -o "$WORKDIR/response.json" -w '%{http_code}' -b "$COOKIE_JAR" -H "X-CSRFToken: $TOKEN" -H "Origin: $ORIGIN" "$ORIGIN/api/v1/projects/")"
[ "$PROJECTS_STATUS" = "403" ] || { echo "prod-boot: ERROR: restricted projects route returned $PROJECTS_STATUS" >&2; exit 1; }
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["error"]["code"] == "password_change_required", d' "$WORKDIR/response.json"
log "forced-change restriction returns 403 password_change_required"

CHANGE_BODY="$(python3 -c 'import json,os; print(json.dumps({"current_password": os.environ["ADMIN_PASSWORD"], "new_password": "ProdBoot-New-Password-98765"}))')"
TOKEN="$(csrf_token)"
CHANGE_STATUS="$(api_post /api/v1/auth/password/change/ "$CHANGE_BODY")"
unset ADMIN_PASSWORD
[ "$CHANGE_STATUS" = "204" ] || { echo "prod-boot: ERROR: password change returned $CHANGE_STATUS" >&2; exit 1; }
if [ -f "$CREDENTIALS" ]; then
  echo "prod-boot: ERROR: bootstrap credentials file was not consumed after password change" >&2
  exit 1
fi
log "password change succeeded and consumed the one-time credentials file"

TOKEN="$(csrf_token)"
PROJECTS_STATUS="$(curl -sS -o "$WORKDIR/response.json" -w '%{http_code}' -b "$COOKIE_JAR" -H "X-CSRFToken: $TOKEN" -H "Origin: $ORIGIN" "$ORIGIN/api/v1/projects/")"
[ "$PROJECTS_STATUS" = "200" ] || { echo "prod-boot: ERROR: projects route returned $PROJECTS_STATUS after change" >&2; exit 1; }

CREATE_STATUS="$(api_post /api/v1/projects/ '{"name":"Prod Boot House"}')"
[ "$CREATE_STATUS" = "201" ] || { echo "prod-boot: ERROR: project create returned $CREATE_STATUS" >&2; exit 1; }
PROJECT_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$WORKDIR/response.json")"

TOKEN="$(csrf_token)"
VALID_UPLOAD_STATUS="$(curl -sS -o "$WORKDIR/response.json" -w '%{http_code}' -c "$COOKIE_JAR" -b "$COOKIE_JAR" \
  -H "X-CSRFToken: $TOKEN" -H "Origin: $ORIGIN" \
  -F "file=@frontend/tests/e2e/fixtures/capture-photo.png;type=image/png" -F "kind=photo" -F "label=ProdBootPhoto" \
  "$ORIGIN/api/v1/projects/$PROJECT_ID/assets/")"
[ "$VALID_UPLOAD_STATUS" = "202" ] || { echo "prod-boot: ERROR: valid image upload returned $VALID_UPLOAD_STATUS" >&2; cat "$WORKDIR/response.json" >&2; exit 1; }

HOSTILE_FILE="$WORKDIR/hostile.png"
printf '<html><script>alert(1)</script></html>' > "$HOSTILE_FILE"
TOKEN="$(csrf_token)"
HOSTILE_STATUS="$(curl -sS -o "$WORKDIR/response.json" -w '%{http_code}' -c "$COOKIE_JAR" -b "$COOKIE_JAR" \
  -H "X-CSRFToken: $TOKEN" -H "Origin: $ORIGIN" \
  -F "file=@$HOSTILE_FILE;type=image/png" -F "kind=photo" -F "label=Hostile" \
  "$ORIGIN/api/v1/projects/$PROJECT_ID/assets/")"
case "$HOSTILE_STATUS" in
  400|415) ;;
  *) echo "prod-boot: ERROR: hostile upload returned $HOSTILE_STATUS (expected rejection)" >&2; exit 1 ;;
esac
log "valid image accepted (202) and hostile HTML-as-PNG rejected ($HOSTILE_STATUS)"

# --- Spoof/throttle isolation (plan 3B.9) -----------------------------------
# Login IP throttle: 30 failed attempts / 15 min per resolved client IP, email
# throttle: 10 / 15 min. Distinct throwaway emails are used so only the IP
# bucket accumulates: 30 failures -> 401 each, 31st -> 429 "throttled".
THROTTLE_TOKEN="$(csrf_token_for "$THROTTLE_JAR")"

attempt_published_login() {
  local email="$1" spoof="$2"
  curl -sS -o "$WORKDIR/response.json" -w '%{http_code}' \
    -c "$THROTTLE_JAR" -b "$THROTTLE_JAR" \
    -H "X-CSRFToken: $THROTTLE_TOKEN" -H "Origin: $ORIGIN" -H "Content-Type: application/json" \
    -H "X-Forwarded-For: $spoof" -H "X-Forwarded-Proto: https" \
    --data-binary "{\"email\":\"$email\",\"password\":\"prod-boot-wrong-password\"}" \
    "$ORIGIN/api/v1/auth/login/"
}

# (1) Published port: the Node proxy never forwards client-supplied
# X-Forwarded-* and the backend trusts only the frontend hop, so rotating
# spoofed headers cannot mint fresh throttle buckets.
for i in $(seq 1 30); do
  STATUS="$(attempt_published_login "throttle-published-$i@example.invalid" "203.0.113.$i")"
  [ "$STATUS" = "401" ] || {
    echo "prod-boot: ERROR: published-port attempt $i returned $STATUS (expected 401)" >&2
    cat "$WORKDIR/response.json" >&2
    exit 1
  }
done
PUBLISHED_STATUS="$(attempt_published_login "throttle-published-31@example.invalid" "203.0.113.231")"
[ "$PUBLISHED_STATUS" = "429" ] || {
  echo "prod-boot: ERROR: published-port attempt 31 returned $PUBLISHED_STATUS (expected 429)" >&2
  cat "$WORKDIR/response.json" >&2
  exit 1
}
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["error"]["code"] == "throttled", d' "$WORKDIR/response.json"
log "published-port spoofed X-Forwarded-* ignored; single bucket throttles 429 after 30"

# (2) Direct request inside the backend container: peer 127.0.0.1 is not a
# trusted proxy hop, so spoofed X-Forwarded-* must be stripped and all attempts
# must share the 127.0.0.1 bucket (separate from the frontend-hop bucket).
compose exec -T \
  -e THROTTLE_TOKEN="$THROTTLE_TOKEN" -e BOOT_ORIGIN="$ORIGIN" \
  backend python - <<'PY'
import json
import os
import sys
import urllib.error
import urllib.request

token = os.environ["THROTTLE_TOKEN"]
origin = os.environ["BOOT_ORIGIN"]


def attempt(index: int) -> tuple[int, str]:
    body = json.dumps(
        {"email": f"throttle-direct-{index}@example.invalid", "password": "prod-boot-wrong-password"}
    ).encode()
    request = urllib.request.Request(
        "http://127.0.0.1:8000/api/v1/auth/login/",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Cookie": f"csrftoken={token}",
            "X-CSRFToken": token,
            "Origin": origin,
            "X-Forwarded-For": f"198.51.100.{index}",
            "X-Forwarded-Proto": "https",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


for attempt_index in range(1, 31):
    status, payload = attempt(attempt_index)
    if status != 401:
        print(f"direct attempt {attempt_index} returned {status}: {payload}", file=sys.stderr)
        sys.exit(1)
status, payload = attempt(31)
if status != 429 or json.loads(payload)["error"]["code"] != "throttled":
    print(f"direct attempt 31 returned {status}: {payload}", file=sys.stderr)
    sys.exit(1)
PY
log "direct untrusted peer strips spoofed X-Forwarded-*; 127.0.0.1 bucket throttles 429 after 30"

# (3) Trusted frontend -> backend hop: the frontend container IP is inside
# BACKEND_TRUSTED_PROXY_CIDRS, so distinct X-Forwarded-For client addresses get
# distinct throttle buckets.
compose exec -T \
  -e THROTTLE_TOKEN="$THROTTLE_TOKEN" -e BOOT_ORIGIN="$ORIGIN" \
  frontend node - <<'JS'
const http = require("node:http");

const token = process.env.THROTTLE_TOKEN;
const origin = process.env.BOOT_ORIGIN;

function attempt(email, forwardedFor) {
  const body = JSON.stringify({ email, password: "prod-boot-wrong-password" });
  return new Promise((resolve, reject) => {
    const request = http.request(
      {
        host: "backend",
        port: 8000,
        path: "/api/v1/auth/login/",
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Content-Length": Buffer.byteLength(body),
          Cookie: `csrftoken=${token}`,
          "X-CSRFToken": token,
          Origin: origin,
          "X-Forwarded-For": forwardedFor,
        },
      },
      (response) => {
        let payload = "";
        response.setEncoding("utf8");
        response.on("data", (chunk) => {
          payload += chunk;
        });
        response.on("end", () => resolve({ status: response.statusCode, payload }));
      },
    );
    request.on("error", reject);
    request.end(body);
  });
}

(async () => {
  const firstIp = "203.0.113.10";
  const secondIp = "203.0.113.11";
  for (let index = 1; index <= 30; index += 1) {
    const { status, payload } = await attempt(
      `throttle-trusted-a-${index}@example.invalid`,
      firstIp,
    );
    if (status !== 401) {
      console.error(`trusted attempt ${index} returned ${status}: ${payload}`);
      process.exit(1);
    }
  }
  const throttled = await attempt("throttle-trusted-a-31@example.invalid", firstIp);
  const throttledCode =
    throttled.status === 429 ? JSON.parse(throttled.payload).error?.code : null;
  if (throttled.status !== 429 || throttledCode !== "throttled") {
    console.error(`trusted attempt 31 returned ${throttled.status}: ${throttled.payload}`);
    process.exit(1);
  }
  const other = await attempt("throttle-trusted-b-1@example.invalid", secondIp);
  if (other.status !== 401) {
    console.error(
      `second trusted client returned ${other.status} (expected 401 on a distinct bucket): ${other.payload}`,
    );
    process.exit(1);
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
JS
log "trusted frontend->backend hop gives distinct throttle buckets per X-Forwarded-For client"

# (4) Traefik overlay chain configuration (plan 3B.9): overlay clears the direct
# published port and pins the proxy -> frontend -> backend trusted hops.
log "asserting Traefik overlay proxy chain configuration"
TRAEFIK_CONFIG="$WORKDIR/traefik-config.json"
# Pin the two values asserted below so an operator shell environment cannot
# override the env file and make the render differ.
PROXY_NETWORK=proxy TRAEFIK_TRUSTED_PROXY_CIDRS=172.29.0.0/24 \
  docker compose -p "$COMPOSE_PROJECT_NAME" --env-file "$ENV_FILE" \
  -f "$ROOT/compose.yaml" -f "$ROOT/compose.traefik.yaml" --profile "*" \
  config --format json > "$TRAEFIK_CONFIG"
python3 - "$TRAEFIK_CONFIG" <<'PY'
import json
import sys

with open(sys.argv[1]) as handle:
    config = json.load(handle)
services = config["services"]
frontend = services["frontend"]
backend = services["backend"]
assert not frontend.get("ports"), f"Traefik overlay still publishes ports: {frontend.get('ports')}"
assert frontend["environment"]["TRUSTED_PROXY_CIDRS"] == "172.29.0.0/24", frontend["environment"]
assert backend["environment"]["TRUSTED_PROXY_CIDRS"] == "172.30.0.0/24", backend["environment"]
proxy = config["networks"]["proxy"]
assert proxy.get("external") is True, proxy
assert proxy.get("name") == "proxy", proxy
PY
log "Traefik overlay clears the published port and pins proxy(172.29.0.0/24)->frontend->backend chain"

# Negative E013: non-loopback bind without explicit ALLOW_DIRECT_EXPOSURE must
# fail the production startup gate (entrypoint refuses before exec).
set +e
E013_OUT="$(compose run --rm --no-deps -T \
  -e APP_BIND=0.0.0.0 -e ALLOW_DIRECT_EXPOSURE=false \
  backend python manage.py check --tag production --fail-level ERROR 2>&1)"
E013_RC=$?
set -e
if [ "$E013_RC" -eq 0 ] || ! printf '%s' "$E013_OUT" | grep -q 'core.E013'; then
  echo "prod-boot: ERROR: non-loopback bind without ALLOW_DIRECT_EXPOSURE did not fail E013" >&2
  exit 1
fi
log "negative E013 check passed"

log "prod-boot verification PASSED"
