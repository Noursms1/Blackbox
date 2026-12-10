from __future__ import annotations

from pathlib import Path

MAX_TEXT_FILE_SIZE = 10 * 1024 * 1024

ENCODINGS = (
    "utf-8",
    "utf-8-sig",
    "cp1256",
    "cp1252",
    "latin-1",
)

def read_text(path: Path) -> tuple[str, str | None]:
    try:
        if path.stat().st_size > MAX_TEXT_FILE_SIZE:
            return "", "File exceeds the 10 MB text-analysis limit."
    except OSError as exc:
        return "", str(exc)

    for encoding in ENCODINGS:
        try:
            return path.read_text(encoding=encoding), None
        except (UnicodeDecodeError, UnicodeError):
            continue
        except OSError as exc:
            return "", str(exc)

    return "", "No supported text encoding could decode this file."

def line_number(text: str, character_offset: int) -> int:
    return text.count("\n", 0, character_offset) + 1

def excerpt_at(text: str, character_offset: int, limit: int = 180) -> str:
    start = text.rfind("\n", 0, character_offset) + 1
    end = text.find("\n", character_offset)

    if end == -1:
        end = len(text)

    return " ".join(text[start:end].strip().split())[:limit]
