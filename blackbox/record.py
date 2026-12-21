"""Record real execution events from a Python run.

A trace is only evidence if a run produced it. This module runs a Python script
under the interpreter's own line tracer and writes the events it saw into the
v2 trace format, with the project it was recorded against and what it watched.

What it can prove, and what it cannot:

- it sees every line executed in a Python frame inside the project, so for a file
  it watched, the absence of a line event is evidence that the line did not run;
- it sees nothing outside the interpreter: a C extension, a child process, a
  database trigger, or code in another language is invisible;
- a file that was never imported during the run was never watched, so the trace
  says nothing about it. Those files are reported as INSUFFICIENT_COVERAGE, never
  as "did not execute";
- it slows the run down, which is why the event count is capped and a cap hit is
  recorded in the trace's limits rather than passed over.

This is one language. Python can be recorded this way because the interpreter
offers the hook; VB6 cannot, and `docs/INSTRUMENTATION.md` records what each
language would need.
"""

from __future__ import annotations

import hashlib
import json
import runpy
import sys
import threading
from pathlib import Path
from typing import Any, Iterable

TRACE_FORMAT = "blackbox-trace/v2"
DEFAULT_MAX_EVENTS = 200_000


def project_digest(root: str | Path) -> str:
    """A fingerprint of the tree a trace was recorded against.

    The same function the calibration harness uses, so a trace can be checked
    against the project it is applied to: a trace from another tree is not
    evidence about this one.
    """

    root_path = Path(root).resolve()
    entries: list[tuple[str, str]] = []
    for path in sorted(root_path.rglob("*")):
        if not path.is_file():
            continue
        if ".git" in path.relative_to(root_path).parts:
            # Version control metadata is not the project the trace ran against.
            continue
        relative = path.relative_to(root_path).as_posix()
        entries.append((relative, hashlib.sha256(path.read_bytes()).hexdigest()))
    return hashlib.sha256(
        json.dumps(entries, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def record(
    project: str | Path,
    script: str | Path,
    out: str | Path,
    *,
    argv: Iterable[str] = (),
    max_events: int = DEFAULT_MAX_EVENTS,
    entry_point: str = "",
    command: str = "",
) -> dict[str, Any]:
    """Run `script` under the line tracer and write the events it saw.

    The script runs in this process, so the caller's environment is the one the
    run gets. Nothing is sandboxed here: the recorder is for a project the user
    has decided to run.
    """

    root = Path(project).resolve()
    target = Path(script).resolve()
    if not target.exists():
        raise FileNotFoundError(f"{target} does not exist")
    if root not in target.parents and target != root:
        raise ValueError(
            f"{target} is outside the project {root}; a trace records one project"
        )

    events: dict[tuple[str, int], str] = {}
    files_seen: set[str] = set()
    truncated = {"hit": False}

    def tracer(frame, event, arg):  # noqa: ANN001 - the interpreter's signature
        if event != "line":
            return tracer
        filename = frame.f_code.co_filename
        try:
            relative = Path(filename).resolve().relative_to(root).as_posix()
        except (ValueError, OSError):
            return tracer
        files_seen.add(relative)
        key = (relative, frame.f_lineno)
        if key not in events:
            if len(events) >= max_events:
                truncated["hit"] = True
                return tracer
            events[key] = frame.f_code.co_name
        return tracer

    # A module already imported by the host process would not be executed again,
    # so the run would record nothing for it and the trace would claim a file was
    # never watched when it was simply never re-run. Set the project's modules
    # aside for the duration, then put the host's back and drop ours.
    def _under_project(module: Any) -> bool:
        source = getattr(module, "__file__", None)
        if not source:
            return False
        try:
            Path(source).resolve().relative_to(root)
            return True
        except (ValueError, OSError):
            return False

    saved = {
        name: module
        for name, module in list(sys.modules.items())
        if _under_project(module)
    }
    for name in saved:
        sys.modules.pop(name, None)

    previous_argv = sys.argv
    previous_path = list(sys.path)
    sys.argv = [str(target), *[str(item) for item in argv]]
    sys.path.insert(0, str(target.parent))
    sys.settrace(tracer)
    threading.settrace(tracer)
    try:
        runpy.run_path(str(target), run_name="__main__")
    finally:
        sys.settrace(None)
        threading.settrace(None)
        sys.argv = previous_argv
        sys.path = previous_path
        for name, module in list(sys.modules.items()):
            if _under_project(module):
                sys.modules.pop(name, None)
        sys.modules.update(saved)

    limits = (
        "Python line events inside the project only. C extensions, child "
        "processes and other languages are not visible; a file the run never "
        "imported was never watched."
    )
    if truncated["hit"]:
        limits += f" The event cap of {max_events} was reached, so later events are missing."

    document = {
        "format": TRACE_FORMAT,
        "project": {
            "id": root.name,
            "sha256": project_digest(root),
            "commit": "",
        },
        "run": {
            "id": f"record-{hashlib.sha256(str(target).encode()).hexdigest()[:8]}",
            "timestamp": "",
            "entry_point": entry_point or target.relative_to(root).as_posix(),
            "command": command or f"python {target.name}",
            "recorder": "python sys.settrace",
        },
        "coverage": {
            "watched": sorted(files_seen),
            "complete": not truncated["hit"],
            "limits": limits,
        },
        "events": [
            {
                "file": file,
                "line": line,
                "function": function,
                "outcome": "executed",
                "evidence": "python line event",
            }
            for (file, line), function in sorted(events.items())
        ],
    }
    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return {
        "path": str(out_path),
        "events": len(document["events"]),
        "files_watched": len(files_seen),
        "complete": document["coverage"]["complete"],
        "project_sha256": document["project"]["sha256"],
    }
