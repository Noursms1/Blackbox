from __future__ import annotations

import base64
import binascii
import re

REDACTED = "[REDACTED]"

# Told to the system owner on every secret finding, in its own field so it
# never mixes with the evidence text.
SECRET_OWNER_ACTION = (
    "Rotate this credential if it is real. Hiding it from this report "
    "protects the report, not the system: the value keeps working until it "
    "is changed."
)

_ASSIGNMENT_RE = re.compile(
    r"(?i)([\"']?[A-Za-z0-9_.-]*(?:password|passwd|pwd|secret|token|api[_-]?key|"
    r"apikey|access[_-]?key|client[_-]?secret|auth[_-]?token)[\"']?)"
    r"(\s*[:=]\s*)"
    r"(\"[^\"]*\"|'[^']*'|[^\s\"';,)]+)"
)

_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-+/=]{8,}")

_PRIVATE_KEY_RE = re.compile(
    r"(?s)-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
)

_AWS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")

_BASE64_RE = re.compile(r"[A-Za-z0-9+/]{20,}={0,2}")

# Text that makes a decoded blob a credential rather than an image or a hash.
_CREDENTIAL_HINT_RE = re.compile(
    r"(?i)(password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]|:\w+@"
)


def _redact_assignment(match: re.Match[str]) -> str:
    value = match.group(3)
    if value.strip("\"'") in {"", REDACTED, "<REDACTED_SECRET>"}:
        return match.group(0)
    return f"{match.group(1)}{match.group(2)}{REDACTED}"


def _redact_base64(match: re.Match[str]) -> str:
    blob = match.group(0)
    padded = blob + "=" * (-len(blob) % 4)
    try:
        decoded = base64.b64decode(padded, validate=False)
    except (binascii.Error, ValueError):
        return blob
    try:
        text = decoded.decode("utf-8", errors="ignore")
    except Exception:
        return blob
    if _CREDENTIAL_HINT_RE.search(text):
        return REDACTED
    return blob


def redact_text(value: str) -> str:
    """Remove credentials from text before it is written or shown.

    Covers assignments (.env, ini, connection strings), bearer tokens,
    private key blocks, cloud access key ids, and base64 blobs that decode to
    something holding a credential.
    """

    if not value:
        return value

    text = _PRIVATE_KEY_RE.sub("[REDACTED PRIVATE KEY BLOCK]", value)
    text = _BEARER_RE.sub(f"Bearer {REDACTED}", text)
    text = _ASSIGNMENT_RE.sub(_redact_assignment, text)
    text = _AWS_KEY_RE.sub(REDACTED, text)
    text = _BASE64_RE.sub(_redact_base64, text)
    return text
