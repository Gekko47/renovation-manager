"""Malware scan backends (plan 7, ADR 0017 C3, ADR 0042).

``none`` is an explicit, recorded production mode: mandatory magic-byte
detection, pixel/size limits and the sandboxed decode/re-encode pipeline still
run, but no malware daemon is contacted. ``clamav`` speaks clamd INSTREAM over a
stdlib socket (no new dependency) and fails closed when unreachable. ``eicar_stub``
detects only the EICAR test string and is for dev/test/e2e only; production
refuses it (S23/S31). An unknown backend raises ``ScannerUnavailable`` — callers
must fail closed, never silently fall back to ``none`` or the stub.
"""

import socket
from collections.abc import Iterable
from enum import Enum
from typing import BinaryIO

from django.conf import settings

EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
_CHUNK = 64 * 1024
SCAN_BACKENDS = ("none", "clamav", "eicar_stub")


class ScanOutcome(Enum):
    CLEAN = "clean"
    INFECTED = "infected"


class ScannerUnavailable(Exception):
    """The scanner could not be reached or gave no usable verdict."""


class NoneScanner:
    """Explicit no-scanner mode; validation/re-encode pipeline still applies."""

    name = "none"

    def scan_stream(self, stream: BinaryIO) -> ScanOutcome:
        # Consume nothing; the mandatory decode/re-encode runs after scanning.
        return ScanOutcome.CLEAN

    def scan_bytes(self, data: bytes) -> ScanOutcome:
        return ScanOutcome.CLEAN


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
        self.host = host if host is not None else str(getattr(settings, "CLAMAV_HOST", "") or "")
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
        if not self.host:
            raise ScannerUnavailable("clamav host is not configured")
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


def configured_backend() -> str:
    return str(getattr(settings, "SCAN_BACKEND", "none") or "").strip()


def get_scanner() -> NoneScanner | EicarStubScanner | ClamAVScanner:
    backend = configured_backend()
    if backend == "none":
        return NoneScanner()
    if backend == "clamav":
        return ClamAVScanner()
    if backend == "eicar_stub":
        return EicarStubScanner()
    raise ScannerUnavailable(f"unknown scan backend: {backend}")
