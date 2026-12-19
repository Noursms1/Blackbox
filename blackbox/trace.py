"""An optional execution trace, and a parser that refuses what it cannot read.

Static analysis can show that a path exists. It cannot show that the path is
taken. A trace can: a run log, an access log or a profiler trace that records
which file and line actually executed.

The format is deliberately small and strict, so a file that does not match it is
refused outright instead of being half-read:

    blackbox-trace v1
    # a comment, ignored
    Modules/modDatabase.bas:12
    Forms/frmProducts.frm:49 3

- the first non-blank, non-comment line is the header, exactly `blackbox-trace v1`
- every record is `file:line`, optionally followed by a count
- `#` starts a comment, and blank lines are ignored
- paths are matched against the analysed project as written, or by their tail if
  the trace records an absolute path

Nothing else is accepted. A file without the header, a record without a line
number, a non-numeric count or an extra column is a format error, and the run
stops with the file and line named.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

TRACE_HEADER = "blackbox-trace v1"


class TraceFormatError(ValueError):
    """The file is not a trace this parser can read. Nothing is half-read."""


@dataclass(frozen=True)
class Trace:
    path: str
    sha256: str
    records: int
    hits: Mapping[str, frozenset[int]]
    tails: Mapping[str, frozenset[int]]

    def observed(self, file: str, start: int | None, end: int | None = None) -> bool:
        """Whether the trace records execution of this file at or inside a range."""

        normalised = _normalise(file)
        lines = self.hits.get(normalised)
        if lines is None:
            lines = self.tails.get(normalised.rsplit("/", 1)[-1])
        if not lines:
            return False
        if start is None:
            return True
        last = end if end is not None else start
        return any(start <= number <= max(last, start) for number in lines)

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "records": self.records,
            "files": len(self.hits),
        }


def _normalise(path: str) -> str:
    value = str(path).strip().replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    return value.lstrip("/")


def load_trace(path: Path) -> Trace:
    """Read a trace, or refuse it and say which line is wrong."""

    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as error:
        raise TraceFormatError(f"{path}: cannot be read ({error})") from error
    except UnicodeDecodeError as error:
        raise TraceFormatError(f"{path}: is not UTF-8 text ({error})") from error

    hits: dict[str, set[int]] = {}
    tails: dict[str, set[int]] = {}
    records = 0
    seen_header = False

    for number, raw_line in enumerate(raw.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if not seen_header:
            if line != TRACE_HEADER:
                raise TraceFormatError(
                    f"{path}: line {number}: expected the header "
                    f"{TRACE_HEADER!r} on the first non-comment line, found "
                    f"{line[:60]!r}"
                )
            seen_header = True
            continue

        parts = line.split()
        if len(parts) > 2:
            raise TraceFormatError(
                f"{path}: line {number}: expected 'file:line' with an optional "
                f"count, found {len(parts)} columns"
            )
        target = parts[0]
        file, separator, line_number = target.rpartition(":")
        if not separator or not file or not line_number.isdigit():
            raise TraceFormatError(
                f"{path}: line {number}: expected 'file:line', found {target[:60]!r}"
            )
        if len(parts) == 2 and not parts[1].isdigit():
            raise TraceFormatError(
                f"{path}: line {number}: the count must be a whole number, found "
                f"{parts[1][:30]!r}"
            )

        normalised = _normalise(file)
        position = int(line_number)
        hits.setdefault(normalised, set()).add(position)
        tails.setdefault(normalised.rsplit("/", 1)[-1], set()).add(position)
        records += 1

    if not seen_header:
        raise TraceFormatError(
            f"{path}: has no header; the first non-comment line must be "
            f"{TRACE_HEADER!r}"
        )
    if not records:
        raise TraceFormatError(
            f"{path}: has the header and no records, so it proves nothing"
        )

    return Trace(
        path=str(path),
        sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        records=records,
        hits={name: frozenset(values) for name, values in hits.items()},
        tails={name: frozenset(values) for name, values in tails.items()},
    )
