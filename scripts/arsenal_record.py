"""Write the record of one analysis of the watched target.

Run by .github/workflows/arsenal-analysis.yml after the engine has written its
bundle. It reads the bundle and the comparison, writes the record that is
committed back to this repository, and prints it.

The record is deliberately small and stable: the full report (tens of megabytes
for a target this size, and it carries absolute paths) stays a workflow
artifact, and what lands in git is the counts, the criteria, the comparison and
one line of history per analysed commit.

Environment (set by the workflow):
  RECORD       directory the record is written to
  TARGET       repository that was analysed
  TARGET_SHA   commit that was analysed
  ENGINE_SHA   commit of this repository that did the analysis
  RUN_URL      the workflow run that produced it
  analysis_exit  exit code of the engine run
  compare_exit   exit code of the comparison, or "skipped"
"""

from __future__ import annotations

import datetime
import json
import os
import pathlib

BUNDLE = pathlib.Path("bundle")
RECORD = pathlib.Path(os.environ.get("RECORD", "analysis/curated-arsenal"))

COUNTERS = (
    "total_files",
    "legacy_files",
    "dependencies",
    "symbols",
    "compatibility_findings",
    "risks",
    "graph_edges",
    "evidence_items",
    "priority_items",
    "call_edges",
    "unresolved_calls",
)


def _load(path: pathlib.Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_entry(now: str) -> dict:
    analysis_exit = os.environ.get("analysis_exit", "unknown")
    compare_exit = os.environ.get("compare_exit", "unknown")
    report = _load(BUNDLE / "report.json")

    entry: dict = {
        "target": os.environ.get("TARGET", ""),
        "commit": os.environ.get("TARGET_SHA", ""),
        "analysed_at": now,
        "engine_commit": os.environ.get("ENGINE_SHA", ""),
        "run": os.environ.get("RUN_URL", ""),
        "status": "ok" if analysis_exit == "0" and report is not None else "failed",
        "analysis_exit": analysis_exit,
        "compare_exit": compare_exit,
    }

    if report is not None:
        summary = report.get("summary") or {}
        coverage = report.get("coverage") or {}
        entry["engine_version"] = (report.get("product") or {}).get("version")
        entry["counts"] = {key: summary.get(key) for key in COUNTERS}
        entry["coverage"] = {
            "files_analysed": coverage.get("files_analysed"),
            "files_total": coverage.get("files_total"),
            "files_not_analysed": coverage.get("files_not_analysed"),
        }
        entry["criteria"] = {
            row.get("criterion"): row.get("status")
            for row in (report.get("criteria_status") or [])
            if isinstance(row, dict)
        }
        gaps = report.get("capability_gaps")
        if isinstance(gaps, dict):
            entry["capability_gaps"] = len(gaps.get("gaps") or gaps.get("items") or [])

    comparison = _load(RECORD / "compare.json")
    if comparison is not None:
        if "findings" in comparison:
            entry["compare"] = {
                "findings_before": comparison["findings"]["before"],
                "findings_after": comparison["findings"]["after"],
                "added": len(comparison["findings"]["added"]),
                "removed": len(comparison["findings"]["removed"]),
                "changed": len(comparison["findings"]["changed"]),
                "gate_passed": comparison["gate"]["passed"],
                "gate_unexplained": comparison["gate"]["unexplained"],
            }
        else:
            entry["compare"] = {"first_run": True}

    return entry


def render(entry: dict) -> str:
    lines = [
        f"# BLACKBOX analysis of {entry['target']}",
        "",
        f"- commit: `{entry['commit']}`",
        f"- analysed: {entry['analysed_at']}",
        f"- engine: v{entry.get('engine_version', 'unknown')} "
        f"at `{entry['engine_commit'][:7]}`",
        f"- status: **{entry['status']}** (analysis exit {entry['analysis_exit']})",
        f"- run: {entry['run']}",
        "",
    ]
    if "counts" in entry:
        lines += ["## What it found", ""]
        lines += [
            f"- {key.replace('_', ' ')}: {value}"
            for key, value in entry["counts"].items()
            if value is not None
        ]
        coverage = entry.get("coverage") or {}
        if coverage.get("files_total"):
            lines.append(
                f"- coverage: {coverage.get('files_analysed')} of "
                f"{coverage.get('files_total')} files analysed"
            )
    if entry.get("criteria"):
        lines += ["", "## Criteria", ""]
        lines += [f"- {name}: {status}" for name, status in entry["criteria"].items()]
    compare = entry.get("compare")
    if compare:
        lines += ["", "## Against the previous run", ""]
        if compare.get("first_run"):
            lines.append("- no previous report was available, so nothing was compared")
        else:
            lines.append(
                f"- findings {compare['findings_before']} -> {compare['findings_after']}: "
                f"{compare['added']} added, {compare['removed']} removed, "
                f"{compare['changed']} changed"
            )
            lines.append(
                f"- gate: {'passed' if compare['gate_passed'] else 'FAILED'} "
                f"({compare['gate_unexplained']} movement(s) with no evidence change)"
            )
    return "\n".join(lines) + "\n"


def main() -> int:
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = build_entry(now)

    RECORD.mkdir(parents=True, exist_ok=True)
    (RECORD / "summary.json").write_text(
        json.dumps(entry, indent=2) + "\n", encoding="utf-8"
    )
    (RECORD / "state.json").write_text(
        json.dumps(
            {
                "commit": entry["commit"],
                "analysed_at": now,
                "engine_commit": entry["engine_commit"],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    with (RECORD / "history.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry, sort_keys=True) + "\n")

    page = render(entry)
    (RECORD / "summary.md").write_text(page, encoding="utf-8")
    print(page)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
