#!/usr/bin/env python3
"""Rebuild the bundled breached-password list from a downloaded source file.

Development tool only: the app never downloads anything (ADR 0059, ADR 0067).

    python3 scripts/build_breached_passwords.py <source.txt>

Source: SecLists tag 2026.2 (commit 145f1f45ba7bc5fd6b3966d3a79bf95654deb20e, MIT),
Passwords/Common-Credentials/xato-net-10-million-passwords-1000000.txt

Only entries of 12-30 characters are kept, because no other password can be
chosen. The output is byte-for-byte reproducible. After a change, update
``LIST_SHA256`` in ``backend/apps/accounts/breached_passwords.py``.
"""

import gzip
import hashlib
import io
import sys
import unicodedata
from pathlib import Path

SOURCE_SHA256 = "424a3e03a17df0a2bc2b3ca749d81b04e79d59cb7aeec8876a5a3f308d0caf51"
OUTPUT = (
    Path(__file__).resolve().parent.parent
    / "backend/apps/accounts/data/breached-passwords.txt.gz"
)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    raw = Path(argv[1]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        print("source checksum does not match the pinned release", file=sys.stderr)
        return 1
    words = {
        unicodedata.normalize("NFKC", line).casefold()
        for line in raw.decode("utf-8", errors="ignore").splitlines()
    }
    kept = sorted(word for word in words if 12 <= len(word) <= 30)
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, mtime=0) as out:
        out.write(("\n".join(kept) + "\n").encode("utf-8"))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(buffer.getvalue())
    print(f"{len(kept)} entries, sha256 {hashlib.sha256(buffer.getvalue()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
