"""SEC-SECRET indirection whitelist (v0.7).

Decision (quoted case): `password="${DB_PASSWORD}"` is treated as safe
indirection (NOT flagged). Surrounding quotes are a value wrapper, not
string concatenation/partial composition. This is deliberate and consistent
with pure-indirection semantics.
"""
from __future__ import annotations

import pytest

from blackbox.ledger.mapping import iter_secret_findings


def flagged(text: str) -> bool:
    return len(iter_secret_findings(text)) > 0


# --- Positive: safe indirection, must NOT be flagged ---

@pytest.mark.parametrize("line", [
    "password=${DB_PASSWORD}",
    "password=$DB_PASSWORD",
    "password={{ secrets.DB_PASSWORD }}",
    'password=os.environ["DB_PASSWORD"]',
    'password=os.environ.get("DB_PASSWORD")',
    'api_key=env("API_KEY")',
    "token=secret://prod/api",
    "password=${DB_PASSWORD}   ",   # trailing whitespace
    "password= ${DB_PASSWORD}",     # leading whitespace in value
    "PASSWORD=${DB_PASSWORD}",      # uppercase key
    'password="${DB_PASSWORD}"',    # quoted wrapper (deliberate: NOT flagged)
])
def test_safe_indirection_not_flagged(line: str) -> None:
    assert flagged(line) is False, iter_secret_findings(line)


# --- Negative: real secrets / partial matches, must STILL be flagged ---

@pytest.mark.parametrize("line", [
    "password=abc${DB_PASSWORD}",
    "password=${DB_PASSWORD}suffix",
    'api_key="sk-" + env("API_KEY")',
    "token=prefix-$SECRET",
    "password=hunter2",
    "api_key=sk_live_abc123",
])
def test_real_or_partial_secret_still_flagged(line: str) -> None:
    assert flagged(line) is True, line


def test_multivalue_line_safe_then_unsafe() -> None:
    text = "password=${DB_PASSWORD} token=abc123"
    findings = iter_secret_findings(text)
    assert len(findings) == 1
    assert "token" in findings[0]["excerpt"].lower()
    # password finding must NOT be present


def test_multivalue_line_unsafe_then_safe() -> None:
    text = "token=abc123 password=${DB_PASSWORD}"
    findings = iter_secret_findings(text)
    assert len(findings) == 1
    assert "token" in findings[0]["excerpt"].lower()


def test_multivalue_line_both_safe() -> None:
    text = "password=${A} token=${B}"
    assert iter_secret_findings(text) == []


def test_multivalue_line_both_unsafe() -> None:
    text = "password=abc token=xyz"
    assert len(iter_secret_findings(text)) == 2


def test_braced_secrets_still_works() -> None:
    text = "api_key = {{ secrets.API_KEY }}"
    assert iter_secret_findings(text) == []
