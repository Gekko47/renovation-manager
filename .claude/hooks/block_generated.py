#!/usr/bin/env python3
"""PreToolUse: refuse direct edits to secrets, lockfiles and generated API files."""

import json
import sys
from pathlib import PurePosixPath

path = PurePosixPath(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))
name = path.name

reason = ""
if name == ".env" or (name.startswith(".env.") and not name.endswith(".example")):
    reason = "environment files hold local secrets; edit the matching .example file instead"
elif name in {"uv.lock", "package-lock.json"}:
    reason = "lockfiles are written by uv/npm"
elif str(path).endswith(("backend/openapi.yaml", "frontend/src/lib/api/schema.d.ts")):
    reason = "generated file; change the serializer or view and run `make schema`"

if reason:
    print(f"Blocked edit to {name}: {reason}.", file=sys.stderr)
    sys.exit(2)
