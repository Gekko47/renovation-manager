#!/bin/sh
# Preflight (plan 0.2): check required tools, record versions. Never fails hard on
# optional Docker absence — reports it so PROGRESS/BLOCKERS can record fallback.
set -u
fail=0
check() {
  name="$1"; shift
  if command -v "$name" >/dev/null 2>&1; then
    printf "%s: " "$name"; "$@" --version 2>&1 | head -1
  elif [ -x ".tools/bin/$name" ]; then
    printf "%s (.tools): " "$name"; ".tools/bin/$name" --version 2>&1 | head -1
  elif [ -x ".tools/node/bin/$name" ]; then
    printf "%s (.tools/node): " "$name"; ".tools/node/bin/$name" --version 2>&1 | head -1
  else
    echo "$name: MISSING"
    fail=1
  fi
}
check git git
check python3 python3
check uv uv
check node node
check npm npm
check make make
if command -v docker >/dev/null 2>&1; then
  docker --version | head -1
  docker compose version 2>&1 | head -1
  docker info >/dev/null 2>&1 && echo "docker daemon: OK" || echo "docker daemon: UNAVAILABLE"
else
  echo "docker: MISSING (Compose written-not-executed locally; CI executes — see docs/BLOCKERS.md)"
fi
# Python 3.13 via uv if available
if [ -x ".tools/bin/uv" ]; then .tools/bin/uv python find 3.13 >/dev/null 2>&1 && echo "python 3.13 (uv): $(.tools/bin/uv python find 3.13)" || echo "python 3.13 (uv): not installed (run: uv python install 3.13)"; fi
exit $fail
