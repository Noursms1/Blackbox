"""Tests for tests/conftest.py root guard (v0.8.4)."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from _pytest.outcomes import Exit

from tests.conftest import _guard_non_root, _is_root


def test_is_root_true_when_euid_zero() -> None:
    with patch("os.geteuid", return_value=0):
        assert _is_root() is True


def test_is_root_false_when_euid_nonzero() -> None:
    with patch("os.geteuid", return_value=1000):
        assert _is_root() is False


def test_guard_aborts_when_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BLACKBOX_ALLOW_ROOT", raising=False)
    with patch("tests.conftest._is_root", return_value=True):
        with pytest.raises(Exit) as exc_info:
            _guard_non_root()
    assert "non-root" in str(exc_info.value)


def test_guard_allows_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BLACKBOX_ALLOW_ROOT", "1")
    with patch("tests.conftest._is_root", return_value=True):
        _guard_non_root()  # must not raise


def test_guard_noop_when_non_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BLACKBOX_ALLOW_ROOT", raising=False)
    with patch("tests.conftest._is_root", return_value=False):
        _guard_non_root()  # must not raise
