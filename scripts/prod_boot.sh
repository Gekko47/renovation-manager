#!/bin/bash
# Production-compose boot verification (Phase 3B, ADR 0044).
# Builds images, starts the release compose.yaml with a minimal .env and Docker
# volumes on a loopback port under a unique Compose project name, checks the
# data survives container recreation, then starts it once more on host folders
# with the documented ownership (10001:10001 / 70:70). Exercises the bootstrap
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
VERSION="v1.0.0-rc5-prodboot"
REGISTRY="local-prodboot"
WORKDIR="$(mktemp -d "$ROOT/.prod-boot-XXXXXX")"
ENV_FILE="$WORKDIR/prod-boot.env"
COOKIE_JAR="$WORKDIR/cookies.txt"
THROTTLE_JAR="$WORKDIR/throttle-cookies.txt"
PASSWORD_FILE="$WORKDIR/login.json"
APP_INSPECT="$WORKDIR/app-inspect.json"
NEW_PASSWORD="ProdBoot-New-Password-98765"

PROJECT_SUFFIX="$(basename -- "$WORKDIR")"
PROJECT_SUFFIX="${PROJECT_SUFFIX#.prod-boot-}"
PROJECT_SUFFIX="$(printf '%s' "$PROJECT_SUFFIX" | tr '[:upper:]' '[:lower:]')"
COMPOSE_PROJECT_NAME="prod-boot-${PROJECT_SUFFIX}"
export COMPOSE_PROJECT_NAME

EGRESS_NS=""
EGRESS_RULES=()
cleanup() {
  local status=$?
  trap - EXIT INT TERM
  local rule
  for rule in "${EGRESS_RULES[@]}"; do
    # shellcheck disable=SC2086
    sudo -n iptables -D DOCKER-USER $rule 2>/dev/null || true
  done
  if [ -n "$EGRESS_NS" ]; then sudo -n ip netns del "$EGRESS_NS" 2>/dev/null || true; fi
  if [ -f "$ENV_FILE" ]; then
    docker compose -p "$COMPOSE_PROJECT_NAME" --env-file "$ENV_FILE" \
      -f "$ROOT/compose.yaml" down -v --remove-orphans >/dev/null 2>&1 || true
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

log "building images ($VERSION)"
RELEASE_VERSION="$VERSION" RELEASE_REGISTRY="$REGISTRY" ./scripts/release.sh build >/dev/null

cat > "$ENV_FILE" <<EOF
PUBLIC_APP_URL=$ORIGIN
POSTGRES_PASSWORD=prod-boot-placeholder-password
ALLOW_INSECURE_HTTP=true
APP_VERSION=$VERSION
APP_IMAGE=$REGISTRY/renovation-app
APP_PORT=$PORT
EOF
# Compose prefers the shell over the env file; keep operator values out.
unset DATA_LOCATION DB_DATA_LOCATION DJANGO_ALLOWED_HOSTS CSRF_TRUSTED_ORIGINS TRUSTED_ORIGINS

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
  compose logs --tail=80 app >&2 || true
  return 1
}
wait_for_url "$ORIGIN/api/v1/health/live"
curl -fsS "$ORIGIN/api/v1/health/ready" | grep -Eq '"status": ?"ok"'
curl -fsS "$ORIGIN/healthz" | grep -Eq '"status": ?"ok"'
log "health live/ready and /healthz OK on published origin"

# The image carries its own pg_dump/pg_restore; they must match the db service.
compose exec -T app python manage.py backup_bundle --timestamp 20000101T000000Z
compose exec -T app python manage.py backup_verify --timestamp 20000101T000000Z
log "in-image backup_bundle and backup_verify OK"

# --- Phase 7 runtime hardening + fail-together restart (ADR 0050, S39) ------
wait_for_app_healthy() {
  local cid="$1" deadline=$((SECONDS + 180)) status
  while [ "$SECONDS" -lt "$deadline" ]; do
    status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}unknown{{end}}' "$cid" 2>/dev/null || echo missing)"
    if [ "$status" = "healthy" ]; then return 0; fi
    sleep 2
  done
  echo "prod-boot: ERROR: app container did not become healthy (status=$status)" >&2
  compose logs --tail=80 app >&2 || true
  return 1
}
APP_CID="$(compose ps -q app)"
[ -n "$APP_CID" ] || { echo "prod-boot: ERROR: app container id not found" >&2; exit 1; }
wait_for_app_healthy "$APP_CID"
docker inspect "$APP_CID" > "$APP_INSPECT"
python3 - "$APP_INSPECT" "$PORT" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)[0]  # docker inspect prints a list
port = sys.argv[2]
assert data["Config"]["User"] == "10001:10001", data["Config"]["User"]
host = data["HostConfig"]
assert host.get("ReadonlyRootfs") is True, host.get("ReadonlyRootfs")
assert "ALL" in (host.get("CapDrop") or []), host.get("CapDrop")
assert host.get("Privileged") is not True, host.get("Privileged")
assert host.get("NetworkMode") != "host", host.get("NetworkMode")
assert host.get("Init") is True, host.get("Init")
assert "no-new-privileges:true" in (host.get("SecurityOpt") or []), host.get("SecurityOpt")
bindings = host.get("PortBindings") or {}
assert set(bindings) == {"8000/tcp"}, bindings
assert len(bindings["8000/tcp"]) == 1, bindings["8000/tcp"]
binding = bindings["8000/tcp"][0]
assert binding.get("HostIp") == "127.0.0.1", binding
assert str(binding.get("HostPort")) == port, binding
for mount in data.get("Mounts") or []:
    blob = f"{mount.get('Source', '')} {mount.get('Destination', '')}"
    assert "docker.sock" not in blob, blob
print("prod-boot: app runtime hardening inspect OK (non-root, read-only, cap-drop ALL, init, single loopback port)")
PY

BEFORE_RESTARTS="$(docker inspect -f '{{.RestartCount}}' "$APP_CID")"
compose exec -T app python - <<'PY'
import os
import signal
import sys

killed = []
for entry in os.listdir("/proc"):
    if not entry.isdigit():
        continue
    try:
        raw = open(f"/proc/{entry}/cmdline", "rb").read()
    except OSError:
        continue
    args = [part.decode("utf-8", "ignore") for part in raw.split(b"\0") if part]
    for index, arg in enumerate(args):
        if arg.endswith("manage.py") and index + 1 < len(args) and args[index + 1] == "worker":
            os.kill(int(entry), signal.SIGKILL)
            killed.append(entry)
            break
if not killed:
    print("prod-boot: no default worker child process found", file=sys.stderr)
    sys.exit(1)
print("prod-boot: killed default worker child pid(s): " + ",".join(killed))
PY
RESTART_DEADLINE=$((SECONDS + 180))
RESTARTED=0
while [ "$SECONDS" -lt "$RESTART_DEADLINE" ]; do
  NOW_RESTARTS="$(docker inspect -f '{{.RestartCount}}' "$APP_CID" 2>/dev/null || echo 0)"
  if [ "$NOW_RESTARTS" -gt "$BEFORE_RESTARTS" ] && \
     curl -fsS "$ORIGIN/api/v1/health/live" >/dev/null 2>&1 && \
     curl -fsS "$ORIGIN/api/v1/health/ready" >/dev/null 2>&1; then
    RESTARTED=1
    break
  fi
  sleep 3
done
[ "$RESTARTED" = "1" ] || {
  echo "prod-boot: ERROR: app did not fail-together/restart after worker child kill" >&2
  compose logs --tail=80 app >&2 || true
  exit 1
}
wait_for_app_healthy "$APP_CID"
log "worker-child kill exited/restarted the app container; ready again"

# The app creates /data/secrets as 0700 owned by 10001, so the unprivileged host
# user cannot look inside it: inspect these files from inside the container.
CREDENTIALS="/data/secrets/bootstrap/admin-credentials.txt"
if ! compose exec -T app test -f "$CREDENTIALS"; then
  echo "prod-boot: ERROR: generated bootstrap credentials file not found at $CREDENTIALS" >&2
  exit 1
fi
file_mode="$(compose exec -T app stat -c '%a' "$CREDENTIALS")"
dir_mode="$(compose exec -T app stat -c '%a' "$(dirname "$CREDENTIALS")")"
key_mode="$(compose exec -T app stat -c '%a' /data/secrets/secret_key)"
[ "$file_mode" = "600" ] || { echo "prod-boot: ERROR: credentials file mode $file_mode != 600" >&2; exit 1; }
[ "$dir_mode" = "700" ] || { echo "prod-boot: ERROR: credentials dir mode $dir_mode != 700" >&2; exit 1; }
[ "$key_mode" = "600" ] || { echo "prod-boot: ERROR: generated secret key mode $key_mode != 600" >&2; exit 1; }
log "generated credentials file (0600/0700) and secret key (0600) present"

CREDENTIALS_JSON="$(compose exec -T app cat "$CREDENTIALS")"
ADMIN_EMAIL="$(CREDENTIALS_JSON="$CREDENTIALS_JSON" python3 -c 'import json,os; print(json.loads(os.environ["CREDENTIALS_JSON"])["email"])')"
ADMIN_PASSWORD="$(CREDENTIALS_JSON="$CREDENTIALS_JSON" python3 -c 'import json,os; print(json.loads(os.environ["CREDENTIALS_JSON"])["password"])')"
unset CREDENTIALS_JSON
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
if ! compose exec -T app test ! -e "$CREDENTIALS"; then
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
PHOTO_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$WORKDIR/response.json")"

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

# The text reader must work inside the hardened image: read-only, no extra
# system libraries, 1 GB of memory (ADR 0069).
compose exec -T app sh -c 'mkdir -p /tmp/read && cat > /tmp/read/tag.jpg' < frontend/tests/e2e/fixtures/price-tag.jpg
READ_OUTPUT="$(compose exec -T app python manage.py ocr_try /tmp/read)"
case "$READ_OUTPUT" in
  *24.95*) ;;
  *) echo "prod-boot: ERROR: the reader did not find the price on the test tag: $READ_OUTPUT" >&2; exit 1 ;;
esac
log "text reader found the price on the test tag inside the image"
# Comparing pictures uses another library in a child of its own (ADR 0070).
compose exec -T app python manage.py shell -c '
from apps.ocr import sandbox
photo = open("/tmp/read/tag.jpg", "rb").read()
points, zoom = sandbox.compare(photo, [photo])[0]
assert points > 100 and 0.99 < zoom < 1.01, (points, zoom)
'
log "a photo was matched with itself inside the image"

# --- Data survives new containers (ADR 0064) --------------------------------
photo_status() {
  curl -sS -o "$WORKDIR/photo.bin" -w '%{http_code}' -b "$COOKIE_JAR" \
    "$ORIGIN/api/v1/projects/$PROJECT_ID/assets/$PHOTO_ID/content/"
}
wait_for_photo() {
  local deadline=$((SECONDS + 60))
  while [ "$SECONDS" -lt "$deadline" ]; do
    if [ "$(photo_status)" = "200" ] && [ -s "$WORKDIR/photo.bin" ]; then return 0; fi
    sleep 2
  done
  echo "prod-boot: ERROR: uploaded photo is not readable" >&2
  return 1
}
wait_for_photo
BEFORE_SUM="$(sha256sum < "$WORKDIR/photo.bin")"
compose down >/dev/null 2>&1
compose up -d --no-build >/dev/null
wait_for_url "$ORIGIN/api/v1/health/ready"
wait_for_photo
[ "$(sha256sum < "$WORKDIR/photo.bin")" = "$BEFORE_SUM" ] || { echo "prod-boot: ERROR: photo changed after recreation" >&2; exit 1; }
log "session, project and photo survived removing and recreating the containers"

# The README backup and restore commands, onto an empty installation.
compose exec -T app python manage.py backup_bundle >/dev/null
compose cp app:/data/backups/. "$WORKDIR/backups-copy" >/dev/null 2>&1
BACKUP_TS="$(find "$WORKDIR/backups-copy" -maxdepth 1 -name 'README-*.txt' | sed 's/.*README-\(.*\)\.txt/\1/' | sort | tail -n 1)"
[ -n "$BACKUP_TS" ] || { echo "prod-boot: ERROR: no backup was copied out" >&2; exit 1; }
compose down -v >/dev/null 2>&1
compose up -d --no-build >/dev/null
wait_for_url "$ORIGIN/api/v1/health/ready"
[ "$(photo_status)" != "200" ] || { echo "prod-boot: ERROR: photo present before the restore" >&2; exit 1; }
tar -C "$WORKDIR/backups-copy" -cf - . | compose exec -T app tar -xf - -C /data/backups
compose stop app >/dev/null 2>&1
compose run --rm -T app python manage.py restore_bundle /data/backups --timestamp "$BACKUP_TS" \
  --confirm --force --confirm-force --restore-secret --force-secret
compose up -d --no-build >/dev/null
wait_for_url "$ORIGIN/api/v1/health/ready"
wait_for_photo
[ "$(sha256sum < "$WORKDIR/photo.bin")" = "$BEFORE_SUM" ] || { echo "prod-boot: ERROR: restored photo differs" >&2; exit 1; }
log "backup copied out, volumes deleted, backup restored: same photo and session"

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

# (1) Published port (Phase 6 single-origin edge): the direct app edge uses
# trust-nothing TRUSTED_PROXY_CIDRS, so rotating spoofed X-Forwarded-* headers
# cannot mint fresh throttle buckets.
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

# (2) Direct request inside the app container: peer 127.0.0.1 is not a
# trusted proxy hop, so spoofed X-Forwarded-* must be stripped and all attempts
# must share the 127.0.0.1 bucket.
compose exec -T \
  -e THROTTLE_TOKEN="$THROTTLE_TOKEN" -e BOOT_ORIGIN="$ORIGIN" \
  app python - <<'PY'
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

# (3) Traefik overlay configures the single trusted proxy hop onto app
# (the trusted-proxy right-to-left CIDR walk is verified by S27 real-socket tests).

# (4) Traefik overlay chain configuration (plan 3B.9/6B.4): overlay clears the
# direct published port and pins the proxy -> app trusted hop.
log "asserting Traefik overlay proxy chain configuration"
TRAEFIK_CONFIG="$WORKDIR/traefik-config.json"
# Pin the two values asserted below so an operator shell environment cannot
# override the env file and make the render differ.
PROXY_NETWORK=proxy PROXY_ROUTER_NAME=renovation-manager PROXY_HOST=app.example.invalid \
PROXY_ENTRYPOINT=websecure PROXY_CERT_RESOLVER=letsencrypt TRAEFIK_TRUSTED_PROXY_CIDRS=172.29.0.0/24 \
  docker compose -p "$COMPOSE_PROJECT_NAME" --env-file "$ENV_FILE" \
  -f "$ROOT/compose.yaml" -f "$ROOT/compose.traefik.yaml" --profile "*" \
  config --format json > "$TRAEFIK_CONFIG"
python3 - "$TRAEFIK_CONFIG" <<'PY'
import json
import sys

with open(sys.argv[1]) as handle:
    config = json.load(handle)
services = config["services"]
assert "frontend" not in services, "frontend service must be removed"
app = services["app"]
assert not app.get("ports"), f"Traefik overlay still publishes ports: {app.get('ports')}"
assert app["environment"]["TRUSTED_PROXY_CIDRS"] == "172.29.0.0/24", app["environment"]
assert "proxy" in app["networks"], app["networks"]
labels = app.get("labels") or {}
assert any("loadbalancer.server.port" in key and value == "8000" for key, value in labels.items()), labels
proxy = config["networks"]["proxy"]
assert proxy.get("external") is True, proxy
assert proxy.get("name") == "proxy", proxy
PY
log "Traefik overlay clears the published port and pins proxy(172.29.0.0/24)->app chain"

# --- App egress (ADR 0063) ---------------------------------------------------
# Changes host networking, so CI runners only. A network namespace stands in
# for an outside host with no route back to the edge subnet.
if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
  compose exec -T app python - <<'PY'
import socket

socket.getaddrinfo("db", 5432)
try:
    socket.getaddrinfo("github.com", 443)
except socket.gaierror:
    pass
else:
    raise SystemExit("app resolved an external name")
PY
  log "app resolves service names but no external names"

  EGRESS_NS="pbext-$PROJECT_SUFFIX"
  sudo -n ip netns add "$EGRESS_NS"
  sudo -n ip link add pbegress0 type veth peer name pbegress1 netns "$EGRESS_NS"
  sudo -n ip addr add 198.51.100.1/24 dev pbegress0
  sudo -n ip link set pbegress0 up
  sudo -n ip netns exec "$EGRESS_NS" ip addr add 198.51.100.2/24 dev pbegress1
  sudo -n ip netns exec "$EGRESS_NS" ip link set pbegress1 up
  sudo -n ip netns exec "$EGRESS_NS" ip link set lo up
  for proto in udp tcp; do
    sudo -n ip netns exec "$EGRESS_NS" iptables -t raw -A PREROUTING -s 172.28.0.0/24 -p "$proto" --dport 9999
  done
  sudo -n ip netns exec "$EGRESS_NS" python3 -m http.server 9999 --bind 198.51.100.2 >/dev/null 2>&1 &
  # Positive control: the listener answers a peer it has a route to.
  wait_for_url http://198.51.100.2:9999/

  send_from_app() {
    compose exec -T app python - <<'PY'
import socket

socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"probe", ("198.51.100.2", 9999))
try:
    socket.create_connection(("198.51.100.2", 9999), timeout=3).close()
except OSError:
    pass
else:
    raise SystemExit("app completed a TCP connection to an outside host")
PY
  }
  packets() {
    sudo -n ip netns exec "$EGRESS_NS" iptables -t raw -nvxL PREROUTING | awk -v p="$1" '$0 ~ "172.28.0.0/24" && $0 ~ p" dpt:9999" {print $1}'
  }

  send_from_app
  sleep 1
  UDP_OPEN="$(packets udp)"
  TCP_OPEN="$(packets tcp)"
  log "no firewall rule: TCP connect failed; packets that still left: udp=$UDP_OPEN tcp=$TCP_OPEN"
  [ "$UDP_OPEN" -gt 0 ] || { echo "prod-boot: ERROR: probe never arrived, so the blocked case would prove nothing" >&2; exit 1; }

  # The documented operator rules (docs/NETWORKING.md); -I puts each on top.
  for rule in "-s 172.28.0.0/24 -j DROP" "-s 172.28.0.0/24 -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN"; do
    # shellcheck disable=SC2086
    sudo -n iptables -I DOCKER-USER $rule
    EGRESS_RULES+=("$rule")
  done
  send_from_app
  sleep 1
  [ "$(packets udp)" = "$UDP_OPEN" ] && [ "$(packets tcp)" = "$TCP_OPEN" ] || {
    echo "prod-boot: ERROR: packets left the app despite the DOCKER-USER rules" >&2
    exit 1
  }
  curl -fsS "$ORIGIN/api/v1/health/live" >/dev/null
  log "DOCKER-USER rules stop outbound packets; the published port still answers"
fi

# Negative E013: non-loopback bind without explicit ALLOW_DIRECT_EXPOSURE must
# fail the production startup gate (entrypoint refuses before exec).
set +e
E013_OUT="$(compose run --rm --no-deps -T \
  -e APP_BIND=0.0.0.0 -e ALLOW_DIRECT_EXPOSURE=false \
  app python manage.py check --tag production --fail-level ERROR 2>&1)"
E013_RC=$?
set -e
if [ "$E013_RC" -eq 0 ] || ! printf '%s' "$E013_OUT" | grep -q 'core.E013'; then
  echo "prod-boot: ERROR: non-loopback bind without ALLOW_DIRECT_EXPOSURE did not fail E013" >&2
  exit 1
fi
log "negative E013 check passed"

# --- Folder storage with the README example (ADR 0064) ----------------------
compose down -v >/dev/null 2>&1
mkdir -p "$WORKDIR/data" "$WORKDIR/postgres"
chown_dir "$WORKDIR/data" "10001:10001"
chown_dir "$WORKDIR/postgres" "70:70"
printf 'DATA_LOCATION=%s\nDB_DATA_LOCATION=%s\n' "$WORKDIR/data" "$WORKDIR/postgres" >> "$ENV_FILE"
# The first YAML block in the README is the short file people copy.
awk '/^```yaml$/ { on = 1; next } /^```$/ && on { exit } on' README.md > "$WORKDIR/compose.yaml"
docker compose -p "$COMPOSE_PROJECT_NAME" --env-file "$ENV_FILE" -f "$WORKDIR/compose.yaml" \
  up -d --no-build --wait --wait-timeout 180 >/dev/null
wait_for_url "$ORIGIN/api/v1/health/ready"
[ -d "$WORKDIR/data/media" ] || { echo "prod-boot: ERROR: data folder is not in use" >&2; exit 1; }
log "README example starts healthy on folders with the documented ownership"

# --- Upgrade from a published release -----------------------------------------
# A real older database: the backup before the migrations must work on it.
UPGRADE_FROM="${PROD_BOOT_UPGRADE_FROM:-v1.0.0-rc3}"
if [ "$(uname -m)" = "x86_64" ]; then
  docker compose -p "$COMPOSE_PROJECT_NAME" --env-file "$ENV_FILE" -f "$WORKDIR/compose.yaml" \
    down -v >/dev/null 2>&1
  sed -i '/^DATA_LOCATION=/d; /^DB_DATA_LOCATION=/d' "$ENV_FILE"
  # Images before rc5 have no healthcheck.py (ADR 0072), so give them the check they came with.
  cat > "$WORKDIR/old-healthcheck.yaml" <<'YAML'
services:
  app:
    healthcheck:
      test: ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health/ready')\" && python manage.py worker_heartbeat --queue default --max-age 900"]
YAML
  APP_IMAGE=ghcr.io/gekko47/renovation-app APP_VERSION="$UPGRADE_FROM" \
    compose -f "$WORKDIR/old-healthcheck.yaml" up -d --wait --wait-timeout 180 >/dev/null
  # Rows from the older release: a renamed type, a type of one's own, and a photo in two rooms.
  FILL="$(cat <<'PY'
import time

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.models import User
from apps.media.models import AssetLink
from apps.media.services import upload_asset
from apps.products.models import ProductOption
from apps.projects.services import create_project
from apps.requirements.models import Category, Requirement, Room

owner = User.objects.get()
project = create_project(owner, {"name": "Upgrade", "currency": "EUR"})
types = Category.objects.filter(project=project)
floor = types.get(name="Flooring")
floor.name = "Our floors"
floor.save()
own = Category.objects.create(project=project, name="Fireplace")
kitchen = Room.objects.create(project=project, name="Kitchen", room_type="kitchen")
bath = Room.objects.create(project=project, name="Bathroom", room_type="bathroom")
items = [
    Requirement.objects.create(project=project, room=room, category=kind, name=name, quantity=1)
    for room, kind, name in [(kitchen, floor, "Kitchen floor"), (bath, own, "Stove")]
]
oak = ProductOption.objects.create(project=project, requirement=items[0], name="Oak")
with open("/tmp/upgrade.png", "rb") as handle:
    upload = SimpleUploadedFile("both.png", handle.read(), content_type="image/png")
photo = upload_asset(owner, project, upload, {"kind": "photo", "label": "Both"})
for _ in range(60):
    photo.refresh_from_db()
    if photo.status == "ready":
        break
    time.sleep(1)
assert photo.status == "ready", photo.status
for target, row in [("room", bath), ("product_option", oak)]:
    AssetLink.objects.create(project=project, asset=photo, target_type=target, target_id=row.id)
PY
)"
  compose exec -T app sh -c 'cat > /tmp/upgrade.png' \
    < frontend/tests/e2e/fixtures/capture-photo.png
  compose exec -T app python manage.py shell -c "$FILL" >/dev/null
  if ! compose up -d --no-build --wait --wait-timeout 180 >/dev/null; then
    echo "prod-boot: ERROR: upgrade from $UPGRADE_FROM did not start" >&2
    compose logs --tail=80 app >&2 || true
    exit 1
  fi
  # Read the backup itself: `logs | grep -q` can fail under pipefail.
  if ! compose exec -T app sh -c \
    'grep -Eq "\"pre_migration\": ?true" /data/backups/manifest-*.json'; then
    echo "prod-boot: ERROR: the upgrade did not back up before migrating" >&2
    compose logs --tail=80 app >&2 || true
    exit 1
  fi
  wait_for_url "$ORIGIN/api/v1/health/ready"
  CHECK="$(cat <<'PY'
from apps.media.models import AssetLink
from apps.products.models import ProductOption
from apps.projects.models import Membership, Project
from apps.products.selectors import photo_summary, photos
from apps.requirements.models import Category, Requirement, Room

project = Project.objects.get(name="Upgrade")
names = lambda model: sorted(model.objects.filter(project=project).values_list("name", flat=True))
kinds = dict(Category.objects.filter(project=project).values_list("name", "kind"))
assert names(Room) == ["Bathroom", "Kitchen"], names(Room)
assert names(Requirement) == ["Kitchen floor", "Stove"], names(Requirement)
assert names(ProductOption) == ["Oak"], names(ProductOption)
assert "Our floors" in kinds and "Fireplace" in kinds, kinds
assert kinds["Fireplace"] == "other" and kinds["Tiling"] == "tiles", kinds
assert Requirement.objects.get(name="Kitchen floor").category.name == "Our floors"
# Nothing is moved: the photo keeps both places and is listed for a person to decide.
assert AssetLink.objects.filter(project=project).count() == 2
summary = photo_summary(photos(Membership.objects.get(project=project)))
assert summary["several_rooms"] == 1, summary
print("upgrade-data-ok")
PY
)"
  UPGRADED="$(compose exec -T app python manage.py shell -c "$CHECK")" || true
  case "$UPGRADED" in
    *upgrade-data-ok*) ;;
    *) echo "prod-boot: ERROR: data changed while upgrading from $UPGRADE_FROM" >&2; exit 1 ;;
  esac
  log "names, types, photos and places from $UPGRADE_FROM are unchanged"
  log "upgraded from $UPGRADE_FROM with a verified backup before the migrations"
else
  log "upgrade check skipped: $UPGRADE_FROM was published for amd64 only"
fi

log "prod-boot verification PASSED"
