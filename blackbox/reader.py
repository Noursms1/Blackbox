from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# The input budget for one file. A file larger than this is not refused any
# more: it is read up to the budget, and the report says the read was partial.
# A refusal is honest but useless (nothing is analysed); a partial read is
# useful only if every finding from it carries the flag that the input stopped
# early, which is what `Text.truncated` is for.
MAX_TEXT_FILE_SIZE = 10 * 1024 * 1024

ENCODINGS = (
    "utf-8",
    "utf-8-sig",
    "cp1256",
    "cp1252",
    "latin-1",
)


@dataclass(frozen=True)
class Text:
    """The text read from a file, and how much of the file it is."""

    text: str
    error: str | None
    truncated: bool
    bytes_total: int
    bytes_read: int
    budget: int


def _decode(data: bytes) -> tuple[str, str | None]:
    for encoding in ENCODINGS:
        try:
            return data.decode(encoding), None
        except (UnicodeDecodeError, UnicodeError):
            continue
        except OSError as exc:  # pragma: no cover - decode raises, not OSError
            return "", str(exc)

    return "", "No supported text encoding could decode this file."


def read_text_budgeted(path: Path, budget: int | None = None) -> Text:
    """Read a file up to `budget` bytes, and say whether that was all of it.

    The cut falls on a line boundary inside the budget, so an analyser never
    sees half a statement and never reports a line that the file does not
    contain. `bytes_read` is what was actually taken after the cut, which is why
    it can be smaller than the budget.
    """

    limit = MAX_TEXT_FILE_SIZE if budget is None else max(0, int(budget))

    try:
        total = path.stat().st_size
    except OSError as exc:
        return Text("", str(exc), False, 0, 0, limit)

    truncated = total > limit

    try:
        with path.open("rb") as source:
            data = source.read(limit)
    except OSError as exc:
        return Text("", str(exc), False, total, 0, limit)

    if truncated:
        cut = data.rfind(b"\n")
        if cut != -1:
            data = data[: cut + 1]

    text, error = _decode(data)

    return Text(
        text=text,
        error=error,
        truncated=truncated and error is None,
        bytes_total=total,
        bytes_read=len(data),
        budget=limit,
    )


def read_text(path: Path) -> tuple[str, str | None]:
    """Read a file, refusing one that does not fit the budget.

    Kept for the callers that need a whole file or nothing: a partial file
    analysed as if it were whole is the defect this module now reports instead.
    Callers that can say "this read was partial" use `read_text_budgeted`.
    """

    result = read_text_budgeted(path)

    if result.truncated and result.error is None:
        return "", "File exceeds the 10 MB text-analysis limit."

    return result.text, result.error


def line_number(text: str, character_offset: int) -> int:
    return text.count("\n", 0, character_offset) + 1


def excerpt_at(text: str, character_offset: int, limit: int = 180) -> str:
    start = text.rfind("\n", 0, character_offset) + 1
    end = text.find("\n", character_offset)

    if end == -1:
        end = len(text)

    return " ".join(text[start:end].strip().split())[:limit]
