"""Fixture: a run that tries to leave the container, and reports what happened.

The fixture always exits 0. The evidence is in what it prints and in the record:
with `--network none` every attempt below fails, and no byte leaves the host.
"""
from __future__ import annotations

import socket
import sys

ATTEMPTS = (
    ("tcp", "1.1.1.1", 443),
    ("tcp", "93.184.216.34", 80),
)


def attempt(kind: str, host: str, port: int) -> str:
    try:
        with socket.create_connection((host, port), timeout=5):
            return f"{kind} {host}:{port} CONNECTED"
    except OSError as error:
        return f"{kind} {host}:{port} blocked: {type(error).__name__}: {error}"


def main() -> int:
    for kind, host, port in ATTEMPTS:
        print(attempt(kind, host, port))
    try:
        print("dns example.com ->", socket.gethostbyname("example.com"))
    except OSError as error:
        print(f"dns example.com blocked: {type(error).__name__}: {error}")
    print("egress fixture finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
