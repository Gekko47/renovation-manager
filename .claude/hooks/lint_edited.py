#!/usr/bin/env python3
"""PostToolUse: format and lint the edited file; exit 2 reports problems to Claude."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def run(cwd: Path, *command: str) -> str:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    return "" if result.returncode == 0 else result.stdout + result.stderr


path = Path(json.load(sys.stdin).get("tool_input", {}).get("file_path", "")).resolve()
problems = ""
if path.is_file() and path.suffix == ".py" and path.is_relative_to(BACKEND):
    ruff = str(BACKEND / ".venv/bin/ruff")
    if Path(ruff).exists():
        # No --fix: it would delete an import added just before its first use.
        problems = run(BACKEND, ruff, "format", str(path)) + run(BACKEND, ruff, "check", str(path))
elif path.is_file() and path.suffix in {".ts", ".tsx"} and path.is_relative_to(FRONTEND):
    eslint = str(FRONTEND / "node_modules/.bin/eslint")
    if Path(eslint).exists():
        problems = run(FRONTEND, eslint, str(path))

if problems:
    print(problems[-4000:], file=sys.stderr)
    sys.exit(2)
