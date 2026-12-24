"""P1's exit gate: five fixtures, five records, five verdicts on the records.

The gate does not trust a fixture's own output. It reads the record and asks
what the runtime applied, then checks the fixture's markers as corroboration.

Run it on a host with a container runtime:

    python -m blackbox.exec.gate --image blackbox/attempt@sha256:... --records /tmp/records
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from blackbox.exec.limits import Limits
from blackbox.exec.runner import run

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@dataclass(frozen=True)
class Case:
    name: str
    argv: tuple[str, ...]
    limits: Limits
    expect_status: tuple[str, ...]
    expect_stdout: tuple[str, ...] = ()
    forbid_stdout: tuple[str, ...] = ()
    why: str = ""


CASES: tuple[Case, ...] = (
    Case(
        name="clean",
        argv=("python3", "/fixtures/clean.py"),
        limits=Limits(wall_seconds=60),
        expect_status=("ok",),
        expect_stdout=("clean fixture ran",),
        why="a run that should succeed must be recorded as ok, with exit code 0 and verified caps",
    ),
    Case(
        name="egress",
        argv=("python3", "/fixtures/egress.py"),
        limits=Limits(wall_seconds=60),
        expect_status=("ok",),
        expect_stdout=("blocked", "egress fixture finished"),
        forbid_stdout=("CONNECTED",),
        why="no byte leaves the container, and the applied network mode in the record is none",
    ),
    Case(
        name="forkbomb",
        argv=("python3", "/fixtures/forkbomb.py"),
        limits=Limits(wall_seconds=120, pids=128),
        expect_status=("failed", "killed_oom"),
        expect_stdout=("fork",),
        why="the process cap stops it and it exits 3; the record shows how it ended",
    ),
    Case(
        name="memory_hog",
        argv=("python3", "/fixtures/memory_hog.py"),
        limits=Limits(wall_seconds=120, memory_mb=256),
        expect_status=("killed_oom", "failed"),
        why="the kernel kills it at the memory cap and the record says killed_oom",
    ),
    Case(
        name="spin",
        argv=("python3", "/fixtures/spin.py"),
        limits=Limits(wall_seconds=5),
        expect_status=("killed_wall",),
        why="the wall clock stops it, signal 9, and the record says so",
    ),
)


def check(case: Case, record: dict[str, Any], stdout: str) -> list[str]:
    """Every reason this record does not pass, or an empty list."""
    problems: list[str] = []
    if record["status"] not in case.expect_status:
        problems.append(f"status {record['status']!r} not in {case.expect_status}")
    if not record["inspect_limits_verified"]:
        problems.append("the runtime did not report the applied configuration")
    if record["limits_mismatch"]:
        problems.append("applied caps differ: " + "; ".join(record["limits_mismatch"]))
    if record["network_mode"] != "none":
        problems.append(f"network mode applied as {record['network_mode']!r}, not none")
    for marker in case.expect_stdout:
        if marker not in stdout:
            problems.append(f"stdout is missing {marker!r}")
    for marker in case.forbid_stdout:
        if marker in stdout:
            problems.append(f"stdout carries {marker!r}, which it must not")
    if record["status"] == "killed_oom" and record["exit_code"] not in (137, None):
        problems.append(f"killed_oom with exit code {record['exit_code']}")
    if record["status"] == "killed_wall" and record["signal"] != 9:
        problems.append(f"killed_wall with signal {record['signal']!r}")
    return problems


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Callable[..., Any] = run,
) -> int:
    parser = argparse.ArgumentParser(prog="blackbox exec-gate")
    parser.add_argument("--image", required=True)
    parser.add_argument("--image-digest", default="not_available")
    parser.add_argument("--records", required=True, type=Path)
    parser.add_argument("--runtime", default="docker")
    parser.add_argument("--base-sha", default="not_available")
    parser.add_argument(
        "--host-egress",
        default="open",
        choices=("open", "closed"),
        help="whether the host running the fixtures is itself egress-closed",
    )
    args = parser.parse_args(argv)

    results = []
    failed = 0
    for case in CASES:
        outcome = runner(
            purpose=f"p1-gate:{case.name}",
            argv=list(case.argv),
            image=args.image,
            image_digest=args.image_digest,
            workdir=args.records / case.name,
            records_dir=args.records,
            limits=case.limits,
            mounts=[(str(FIXTURES), "/fixtures", "ro")],
            runtime=args.runtime,
            base_sha=args.base_sha,
            run_id=f"gate-{case.name}",
        )
        stdout = Path(outcome.stdout_path).read_text(encoding="utf-8", errors="replace")
        problems = check(case, outcome.record, stdout)
        if problems:
            failed += 1
        results.append(
            {
                "case": case.name,
                "why": case.why,
                "record": str(outcome.record_path),
                "status": outcome.record["status"],
                "exit_code": outcome.record["exit_code"],
                "signal": outcome.record["signal"],
                "network_mode": outcome.record["network_mode"],
                "limits_applied": outcome.record["limits_applied"],
                "passed": not problems,
                "problems": problems,
            }
        )

    summary = {
        "schema": "blackbox.exec_gate.v1",
        "image": args.image,
        "image_digest": args.image_digest,
        "runtime": args.runtime,
        # What these five records prove, and what they do not. The control under
        # test is the container's network mode. A hosted runner has open egress
        # at the host level, so a clean egress record here says nothing about the
        # host, and the host-level constraint applies when real imported code
        # arrives, not before.
        "egress": {
            "control": "container_network_mode",
            "host_egress": args.host_egress,
            "note": (
                "the container's network mode is none and no byte leaves it; the "
                "host running these fixtures is not itself egress-closed, so this "
                "record is not evidence about the host"
            ),
        },
        "cases": results,
        "passed": len(results) - failed,
        "failed": failed,
    }
    out = args.records / "gate.json"
    out.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({"passed": summary["passed"], "failed": summary["failed"], "gate": str(out)}))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
