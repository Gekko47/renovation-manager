#!/usr/bin/env python3
"""Container healthcheck (ADR 0072): is the website ready, and is the worker alive?

Docker runs this all day, so it uses only a little of the standard library.
Starting Django here once took 96% of the processor time of an idle server.
"""

import http.client
import os
import sys
import time
from urllib.parse import urlsplit


def heartbeat_file(queue: str) -> str:
    """The worker touches this each time it has written its heartbeat to the database."""
    return os.path.join(os.environ.get("TMPDIR") or "/tmp", f"renovation-worker-{queue}")


def is_ready(url: str) -> bool:
    parts = urlsplit(url)
    connection = http.client.HTTPConnection(parts.netloc, timeout=8)
    try:
        connection.request("GET", parts.path)
        return connection.getresponse().status == 200
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def is_beating(queue: str, max_age: float) -> bool:
    try:
        return time.time() - os.stat(heartbeat_file(queue)).st_mtime <= max_age
    except OSError:
        return False


def main(argv: list[str]) -> int:
    """``healthcheck.py QUEUE MAX_AGE [READY_URL]``"""
    queue, max_age, *urls = argv
    if not is_beating(queue, float(max_age)):
        print(f"worker heartbeat missing or stale for queue {queue}")
        return 1
    if not all(is_ready(url) for url in urls):
        print("web server not ready")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
