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
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from blackbox import limits

TRACE_HEADER = "blackbox-trace v1"

#: How many events the waterfall keeps, read from the named bound so the number
#: has one home. A sequence is a page, and a page is not the trace.
SEQUENCE_LIMIT = limits.value_of("trace_events")
TRACE_JSON_FORMAT = "blackbox-trace/v2"

# What a trace can say about one line of code. Two of these are observations and
# two are admissions: absence of an event is not evidence that the code did not
# run, and a trace that watched only the login flow says nothing about the
# invoice screen.
OBSERVED_EXECUTION = "OBSERVED_EXECUTION"
OBSERVED_NOT_EXECUTED = "OBSERVED_NOT_EXECUTED"
NOT_OBSERVED = "NOT_OBSERVED"
INSUFFICIENT_COVERAGE = "INSUFFICIENT_COVERAGE"
STATES: tuple[str, ...] = (
    OBSERVED_EXECUTION,
    OBSERVED_NOT_EXECUTED,
    NOT_OBSERVED,
    INSUFFICIENT_COVERAGE,
)
# Only these two are scored against a probability: one observed to run, one
# observed not to run because the mechanism proves absence.
SCORABLE_STATES: tuple[str, ...] = (OBSERVED_EXECUTION, OBSERVED_NOT_EXECUTED)


class TraceFormatError(ValueError):
    """The file is not a trace this parser can read. Nothing is half-read."""


@dataclass(frozen=True)
class Coverage:
    """What the recording mechanism actually watched, and what it proves.

    `complete` is the strong claim: for the watched files, the mechanism would
    have recorded an event if the line had run, so absence is evidence. Without
    it, absence proves nothing and the line is NOT_OBSERVED.
    """

    watched: tuple[str, ...] = ()
    complete: bool = False
    limits: str = ""

    def covers(self, file: str) -> bool:
        from fnmatch import fnmatch

        normalised = _normalise(file)
        for pattern in self.watched:
            candidate = _normalise(pattern)
            if fnmatch(normalised, candidate) or normalised.startswith(
                candidate.rstrip("*").rstrip("/") + "/"
            ):
                return True
        return False

    def as_dict(self) -> dict[str, Any]:
        return {
            "watched": list(self.watched),
            "complete": self.complete,
            "limits": self.limits,
        }


@dataclass(frozen=True)
class Trace:
    path: str
    sha256: str
    records: int
    hits: Mapping[str, frozenset[int]]
    tails: Mapping[str, frozenset[int]]
    coverage: Coverage = Coverage()
    run: Mapping[str, Any] = field(default_factory=dict)
    #: The events in the order the trace records them, bounded. The order is the
    #: one thing this format carries that a set of hits does not: a run log is a
    #: sequence, so a reader can see what ran before what. It carries no
    #: duration, and nothing here turns a position into one.
    sequence: tuple[tuple[str, int], ...] = ()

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

    def state(self, file: str, start: int | None, end: int | None = None) -> str:
        """What this trace can say about one line, out of four possible answers.

        A hit is an observation of execution. A miss is only an observation of
        non-execution when the mechanism proves it watched that line; otherwise
        the honest answers are "not observed" or "coverage was insufficient",
        and neither may be scored as "did not run".
        """

        if self.observed(file, start, end):
            return OBSERVED_EXECUTION
        watched = self.coverage.covers(file)
        if not watched and (self.coverage.watched or self.coverage.limits):
            return INSUFFICIENT_COVERAGE
        if watched and self.coverage.complete:
            return OBSERVED_NOT_EXECUTED
        return NOT_OBSERVED

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "records": self.records,
            "files": len(self.hits),
            "coverage": self.coverage.as_dict(),
            "run": dict(self.run),
        }


def _normalise(path: str) -> str:
    value = str(path).strip().replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    return value.lstrip("/")


def load_trace(path: Path) -> Trace:
    """Read a trace, or refuse it and say what is wrong with it.

    Two formats: the line format above, and a JSON document that also carries
    what was watched and under which run. The line format can only ever say
    OBSERVED_EXECUTION or NOT_OBSERVED, because it makes no coverage claim.
    """

    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as error:
        raise TraceFormatError(f"{path}: cannot be read ({error})") from error
    except UnicodeDecodeError as error:
        raise TraceFormatError(f"{path}: is not UTF-8 text ({error})") from error

    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("{"):
            return _load_json_trace(path, raw)
        break
    return _load_line_trace(path, raw)


def _load_json_trace(path: Path, raw: str) -> Trace:
    """The JSON format: events plus what the run watched and under what run id."""

    try:
        document = json.loads(raw)
    except json.JSONDecodeError as error:
        raise TraceFormatError(f"{path}: is not valid JSON ({error})") from error
    if not isinstance(document, dict):
        raise TraceFormatError(f"{path}: the document must be an object")
    if document.get("format") != TRACE_JSON_FORMAT:
        raise TraceFormatError(
            f"{path}: expected format {TRACE_JSON_FORMAT!r}, found "
            f"{document.get('format')!r}"
        )

    events = document.get("events")
    if not isinstance(events, list) or not events:
        raise TraceFormatError(f"{path}: has no events, so it proves nothing")

    hits: dict[str, set[int]] = {}
    tails: dict[str, set[int]] = {}
    sequence: list[tuple[str, int]] = []
    records = 0
    for index, event in enumerate(events, start=1):
        if not isinstance(event, dict):
            raise TraceFormatError(f"{path}: event {index} is not an object")
        file = str(event.get("file") or "").strip()
        line = event.get("line")
        if not file:
            raise TraceFormatError(f"{path}: event {index} has no file")
        if not isinstance(line, int) or isinstance(line, bool) or line < 1:
            raise TraceFormatError(
                f"{path}: event {index} has no line number, so it locates nothing"
            )
        outcome = str(event.get("outcome") or "executed").strip().lower()
        if outcome not in {"executed", "not_executed"}:
            raise TraceFormatError(
                f"{path}: event {index} has outcome {outcome!r}; expected "
                "'executed' or 'not_executed'"
            )
        if outcome == "not_executed":
            # An explicit miss is a coverage claim, not a hit.
            continue
        normalised = _normalise(file)
        hits.setdefault(normalised, set()).add(line)
        tails.setdefault(normalised.rsplit("/", 1)[-1], set()).add(line)
        records += 1
        if len(sequence) < SEQUENCE_LIMIT:
            sequence.append((normalised, line))

    coverage_document = document.get("coverage") or {}
    if not isinstance(coverage_document, dict):
        raise TraceFormatError(f"{path}: coverage must be an object")
    watched = coverage_document.get("watched") or []
    if not isinstance(watched, list):
        raise TraceFormatError(f"{path}: coverage.watched must be a list")
    coverage = Coverage(
        watched=tuple(str(item) for item in watched),
        complete=bool(coverage_document.get("complete")),
        limits=str(coverage_document.get("limits") or ""),
    )
    if not records and not watched:
        raise TraceFormatError(
            f"{path}: records no executed event and claims no coverage, so it "
            "proves nothing"
        )

    return Trace(
        path=str(path),
        sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        records=records,
        hits={name: frozenset(values) for name, values in hits.items()},
        tails={name: frozenset(values) for name, values in tails.items()},
        coverage=coverage,
        run={
            key: document.get(key)
            for key in ("project", "run")
            if isinstance(document.get(key), dict)
        },
        sequence=tuple(sequence),
    )


def _load_line_trace(path: Path, raw: str) -> Trace:
    """The original line format: a hit list, with no coverage claim."""

    hits: dict[str, set[int]] = {}
    tails: dict[str, set[int]] = {}
    sequence: list[tuple[str, int]] = []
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
        if len(sequence) < SEQUENCE_LIMIT:
            sequence.append((normalised, position))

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
        sequence=tuple(sequence),
    )
