"""Malware scan backends (plan 7, ADR 0017 C3).

``clamav`` speaks clamd INSTREAM over a stdlib socket (no new dependency).
``eicar_stub`` detects only the EICAR test string and is for dev/test only;
production refuses it (S23). Scanner outage raises ``ScannerUnavailable`` —
callers must fail closed, never fall back to the stub or serve unscanned
bytes.
"""

import socket
from collections.abc import Iterable
from enum import Enum
from typing import BinaryIO

from django.conf import settings

EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
_CHUNK = 64 * 1024


class ScanOutcome(Enum):
    CLEAN = "clean"
    INFECTED = "infected"


class ScannerUnavailable(Exception):
    """The scanner could not be reached or gave no usable verdict."""


class EicarStubScanner:
    name = "eicar_stub"

    def scan_stream(self, stream: BinaryIO) -> ScanOutcome:
        tail = b""
        while True:
            chunk = stream.read(_CHUNK)
            if not chunk:
                break
            window = tail + chunk
            if EICAR in window:
                return ScanOutcome.INFECTED
            tail = window[-len(EICAR) :]
        return ScanOutcome.CLEAN

    def scan_bytes(self, data: bytes) -> ScanOutcome:
        return ScanOutcome.INFECTED if EICAR in data else ScanOutcome.CLEAN


class ClamAVScanner:
    name = "clamav"

    def __init__(
        self, host: str | None = None, port: int | None = None, timeout: float = 30.0
    ) -> None:
        self.host = host or str(getattr(settings, "CLAMAV_HOST", "clamav"))
        self.port = port if port is not None else int(getattr(settings, "CLAMAV_PORT", 3310))
        self.timeout = timeout

    def scan_stream(self, stream: BinaryIO) -> ScanOutcome:
        def chunks() -> Iterable[bytes]:
            while True:
                chunk = stream.read(_CHUNK)
                if not chunk:
                    break
                yield chunk

        return self.scan_chunks(chunks())

    def scan_bytes(self, data: bytes) -> ScanOutcome:
        return self.scan_chunks([data])

    def scan_chunks(self, chunks: Iterable[bytes]) -> ScanOutcome:
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                sock.settimeout(self.timeout)
                sock.sendall(b"zINSTREAM\x00")
                for chunk in chunks:
                    sock.sendall(len(chunk).to_bytes(4, "big") + chunk)
                sock.sendall((0).to_bytes(4, "big"))
                response = b""
                while True:
                    data = sock.recv(_CHUNK)
                    if not data:
                        break
                    response += data
                    if b"\n" in data:
                        break
        except OSError as exc:
            raise ScannerUnavailable("clamav unreachable") from exc
        text = response.decode("utf-8", "replace")
        if "FOUND" in text:
            return ScanOutcome.INFECTED
        if "OK" in text:
            return ScanOutcome.CLEAN
        raise ScannerUnavailable("clamav gave no verdict")


def get_scanner() -> EicarStubScanner | ClamAVScanner:
    backend = str(getattr(settings, "SCAN_BACKEND", "eicar_stub"))
    if backend == "clamav":
        return ClamAVScanner()
    if backend == "eicar_stub":
        return EicarStubScanner()
    raise ScannerUnavailable(f"unknown scan backend: {backend}")
