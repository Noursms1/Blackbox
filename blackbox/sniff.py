"""Identify a file by what it is, not only by its extension.

The detector names a file from its suffix. When the suffix is unknown or absent,
the file is not a mystery: it has a first line, a magic number and a shape. This
module reads those and says what the file turned out to be, so a capability gap
record can say "5 .png, 2 extensionless: LICENSE and .gitignore" instead of
"7 unrecognised".

It never guesses silently: every identification carries the evidence that
produced it, and a file it cannot place is reported as unidentified rather than
assigned a convenient type.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "PNG image"),
    (b"\xff\xd8\xff", "JPEG image"),
    (b"GIF87a", "GIF image"),
    (b"GIF89a", "GIF image"),
    (b"%PDF-", "PDF document"),
    (b"PK\x03\x04", "ZIP archive (or a document inside one)"),
    (b"\x1f\x8b", "gzip archive"),
    (b"SQLite format 3\x00", "SQLite database"),
    (b"\x7fELF", "ELF binary"),
    (b"MZ", "Windows executable"),
    (b"OTTO", "OpenType font"),
    (b"\x00\x01\x00\x00", "TrueType font"),
    (b"wOFF", "WOFF font"),
    (b"wOF2", "WOFF2 font"),
)

_LICENSE = re.compile(
    r"(?i)\b(mit license|apache license|gnu general public license|"
    r"bsd license|mozilla public license|creative commons)\b"
)
_GITIGNORE = re.compile(r"(?m)^\s*(?:#|/?[A-Za-z0-9_.*-]+/?\s*$)")
_SHEBANG = re.compile(r"^#!\s*(\S+)(?:\s+(\S+))?")
_MARKUP = re.compile(r"(?i)^\s*(?:<!doctype\s+html|<html\b)")
_STYLESHEET = re.compile(r"(?m)^\s*[.#@:a-zA-Z\[][^{}\n]*\{[^{}]*\}")
_SFC = re.compile(r"(?is)<template\b.*?</template>.*?<script\b")
_JS = re.compile(
    r"(?m)^\s*(?:var|let|const|function|import|export|class|\"use strict\")\b"
)
_JSON_START = re.compile(r"^\s*[\[{]")


def _is_text(raw: bytes) -> bool:
    """UTF-8 that decodes and carries almost no control characters is text.

    Counting ASCII bytes alone marks every non-English file as binary, which is
    how an Arabic locale file was once reported as binary data.
    """

    sample = raw[:4096]
    try:
        decoded = sample.decode("utf-8")
    except UnicodeDecodeError:
        return False
    control = sum(
        1 for character in decoded if ord(character) < 32 and character not in "\t\n\r"
    )
    return control <= max(1, len(decoded) // 100)


def _text_head(raw: bytes, limit: int = 4096) -> str:
    return raw[:limit].decode("utf-8", errors="ignore")


def identify(path: Path, raw: bytes | None = None) -> dict[str, Any]:
    """What this file is, with the evidence for the answer."""

    name = path.name.lower()
    suffix = path.suffix.lower()
    if raw is None:
        try:
            raw = path.read_bytes()[:8192]
        except OSError as error:
            return {
                "kind": "unreadable",
                "evidence": str(error),
                "text": False,
            }

    for magic, kind in _MAGIC:
        if raw.startswith(magic):
            signature = " ".join(f"{byte:02X}" for byte in magic[:6])
            return {
                "kind": kind,
                "evidence": f"signature {signature} at the start of the file",
                "text": False,
            }

    if not raw:
        return {"kind": "empty file", "evidence": "no bytes", "text": False}

    head = _text_head(raw)
    if not _is_text(raw):
        return {
            "kind": "binary data",
            "evidence": "the bytes do not decode as UTF-8 text, or carry control characters",
            "text": False,
        }

    if _SFC.search(raw[:8192].decode("utf-8", errors="ignore")):
        return {
            "kind": "single-file component (template plus script)",
            "evidence": "a template block followed by a script block",
            "text": True,
        }
    if _MARKUP.match(head):
        return {"kind": "HTML document", "evidence": "starts with a doctype or <html>", "text": True}
    if _JSON_START.match(head):
        try:
            json.loads(raw.decode("utf-8"))
            return {"kind": "JSON document", "evidence": "parses as JSON", "text": True}
        except (ValueError, UnicodeDecodeError):
            return {
                "kind": "text that starts like JSON but does not parse",
                "evidence": "first character is { or [ and the document is not valid JSON",
                "text": True,
            }
    if _STYLESHEET.search(head):
        return {"kind": "CSS stylesheet", "evidence": "selector blocks with braces", "text": True}
    if _SHEBANG.match(head):
        match = _SHEBANG.match(head)
        return {
            "kind": "script with a shebang",
            "evidence": f"starts with #! {match.group(1)}",
            "text": True,
        }
    if _JS.search(head):
        return {"kind": "JavaScript source", "evidence": "script statements at line start", "text": True}
    if name in {"license", "licence", "copying", "notice"} or _LICENSE.search(head):
        return {"kind": "licence text", "evidence": "licence wording in the file", "text": True}
    if name.startswith(".git") or (name in {"", ".gitignore"} and _GITIGNORE.match(head)):
        return {"kind": "repository control file", "evidence": "name and ignore patterns", "text": True}
    if suffix in {".md", ".markdown"} or head.lstrip().startswith("#"):
        return {"kind": "Markdown or plain text", "evidence": "heading markers or extension", "text": True}

    lines = [line for line in head.splitlines() if line.strip()]
    if lines and all(len(line) < 200 for line in lines):
        return {"kind": "plain text", "evidence": "printable text, no structure recognised", "text": True}
    return {"kind": "unidentified", "evidence": "no known signature and no recognised structure", "text": True}
