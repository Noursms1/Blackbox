from __future__ import annotations

import os
import pytest


def _is_root() -> bool:
    """Return True if running as root (uid 0)."""
    return hasattr(os, "geteuid") and os.geteuid() == 0


def _guard_non_root() -> None:
    """Abort session if root without override.

    Root bypasses chmod(read-only) and historically masked real Sandbox/
    rollback bugs as false positives.
    """
    if not _is_root():
        return
    if os.environ.get("BLACKBOX_ALLOW_ROOT") == "1":
        return
    pytest.exit(
        "Tests must run as non-root.\n"
        "Root bypasses chmod-based read-only enforcement and yields false\n"
        "positives in sandbox and rollback tests. Run as a normal user, or\n"
        "set BLACKBOX_ALLOW_ROOT=1 to override at your own risk.",
        returncode=1,
    )


@pytest.fixture(scope="session", autouse=True)
def _enforce_non_root() -> None:
    _guard_non_root()
