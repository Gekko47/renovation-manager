import os

from config.settings.base import *  # noqa: F403

DEBUG = True
# Explicit dev default (ADR 0042): base production default is `none`; local dev
# stacks use the EICAR stub explicitly unless SCAN_BACKEND is set.
SCAN_BACKEND = os.environ.get("SCAN_BACKEND", "").strip() or "eicar_stub"
