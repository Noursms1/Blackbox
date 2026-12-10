from __future__ import annotations

import hashlib
import re

_WS_RE = re.compile(r"\s+")
# Trailing comment markers: VB/ASP ', SQL/Delphi -- or // (only when preceded by code)
_TRAILING_COMMENT_RE = re.compile(r"(?P<code>\S.*?)\s+(?:'|--|//).*$")


def normalize_path(path: str) -> str:
    return path.replace("\\", "/")


def normalize_excerpt(excerpt: str) -> str:
    text = (excerpt or "").strip()
    text = _WS_RE.sub(" ", text)
    # Remove trailing comments only when there is code before the marker.
    m = _TRAILING_COMMENT_RE.match(text)
    if m:
        text = m.group("code").rstrip()
    text = text.lower()
    return text[:200]


def compute_fingerprint(reason_code: str, path: str, excerpt: str) -> str:
    normalized = "\x1f".join(
        [
            str(reason_code),
            normalize_path(path),
            normalize_excerpt(excerpt),
        ]
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
