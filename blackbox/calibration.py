"""How well the estimate matches what was observed.

The probability model answers "how likely is this problem to be real and to
bite". Calibration asks a narrower question that can be checked: of the findings
the model scored at a given level, what share were actually observed to execute?
A model that says 0.8 about everything and is right six times in ten is not
calibrated, however carefully its equation is argued.

The only observation this tool has is a trace. Without one there is nothing to
compare against, and this module says so instead of producing a number. With one,
it reports the Brier score, the same score for a model that always predicts the
observed base rate, the skill against that baseline, and a table by predicted
band. Every input is hashed into the result, so a calibration figure can be tied
to the project and the trace that produced it.

A trace is evidence of one run, not of every run: a finding absent from the trace
was not observed to execute, which is not the same as observed not to execute.
The document carries that distinction rather than letting the number imply more.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from blackbox.scanner import analyse_project
from blackbox.trace import load_trace

SCHEMA = "blackbox.calibration.v1"

# Fixed bands, so two runs are comparable: the model's own buckets are not
# allowed to move to make a result look better.
BAND_EDGES: tuple[float, ...] = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0001)


def _band(probability: float) -> str:
    for low, high in zip(BAND_EDGES, BAND_EDGES[1:]):
        if low <= probability < high:
            return f"{low:.1f}-{min(high, 1.0):.1f}"
    return f"{BAND_EDGES[-2]:.1f}-1.0"


def _digest(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _project_digest(report: Mapping[str, Any]) -> str:
    """A fingerprint of the analysed tree: every file and its hash."""

    return _digest(
        sorted(
            (str(record.get("path")), str(record.get("sha256")))
            for record in report.get("files") or []
        )
    )


def _trace_digest(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _score_rows(items: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in items:
        probability = item.get("probability")
        if probability is None:
            # An unestimated finding is not a prediction, so it is counted and
            # left out of the arithmetic rather than scored as zero.
            continue
        observation = item.get("observation") or {}
        rows.append(
            {
                "finding_id": item.get("finding_id"),
                "file": item.get("file"),
                "line": item.get("line"),
                "claim": item.get("claim"),
                "probability": float(probability),
                "observed": 1 if observation.get("observed") else 0,
                "band": _band(float(probability)),
            }
        )
    return rows


def _brier(rows: list[Mapping[str, Any]], *, constant: float | None = None) -> float:
    if not rows:
        return 0.0
    total = 0.0
    for row in rows:
        predicted = constant if constant is not None else float(row["probability"])
        total += (predicted - float(row["observed"])) ** 2
    return round(total / len(rows), 6)


def _bands(rows: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    labels = [f"{low:.1f}-{min(high, 1.0):.1f}" for low, high in zip(BAND_EDGES, BAND_EDGES[1:])]
    table: list[dict[str, Any]] = []
    for label in labels:
        members = [row for row in rows if row["band"] == label]
        table.append(
            {
                "band": label,
                "findings": len(members),
                "mean_predicted": (
                    round(sum(float(row["probability"]) for row in members) / len(members), 4)
                    if members
                    else None
                ),
                "observed": sum(int(row["observed"]) for row in members),
                "observed_rate": (
                    round(sum(int(row["observed"]) for row in members) / len(members), 4)
                    if members
                    else None
                ),
            }
        )
    return table


def calibrate(project: str | Path, trace_path: str | Path, *, facts: Any = None) -> dict[str, Any]:
    """Score one project against one trace, and hash both inputs into the result."""

    trace = load_trace(Path(trace_path))
    report = analyse_project(Path(project), trace=trace, include_review=False, facts=facts)
    items = (report.get("probability") or {}).get("items") or []
    rows = _score_rows(items)
    observed = sum(row["observed"] for row in rows)
    base_rate = round(observed / len(rows), 6) if rows else 0.0
    brier = _brier(rows)
    baseline = _brier(rows, constant=base_rate) if rows else 0.0
    return {
        "project": str(Path(project).resolve()),
        "trace": str(Path(trace_path).resolve()),
        "trace_records": trace.records,
        "findings": len(items),
        "scored": len(rows),
        "unestimated": len(items) - len(rows),
        "observed": observed,
        "base_rate": base_rate,
        "brier": brier,
        "brier_at_base_rate": baseline,
        "skill": round(1 - (brier / baseline), 6) if baseline else None,
        "bands": _bands(rows),
        "inputs": {
            "project_sha256": _project_digest(report),
            "trace_sha256": _trace_digest(trace_path),
        },
        "rows": rows,
    }


def calibrate_corpus(
    entries: Iterable[Mapping[str, Any]], *, corpus_kind: str = "synthetic"
) -> dict[str, Any]:
    """Run several project/trace pairs and pool them into one document.

    `corpus_kind` says what the traces are: a trace recorded from a real run, or
    one written by hand to exercise the harness. A pooled number means different
    things in those two cases, so the document states which it is.
    """

    results: list[dict[str, Any]] = []
    pooled: list[dict[str, Any]] = []
    for entry in entries:
        result = calibrate(entry["project"], entry["trace"])
        result["label"] = entry.get("label") or Path(entry["project"]).name
        results.append(result)
        pooled.extend(result["rows"])

    observed = sum(row["observed"] for row in pooled)
    base_rate = round(observed / len(pooled), 6) if pooled else 0.0
    brier = _brier(pooled)
    baseline = _brier(pooled, constant=base_rate) if pooled else 0.0
    return {
        "schema": SCHEMA,
        "corpus_kind": corpus_kind,
        "pairs": len(results),
        "findings": sum(result["findings"] for result in results),
        "scored": len(pooled),
        "observed": observed,
        "base_rate": base_rate,
        "brier": brier,
        "brier_at_base_rate": baseline,
        "skill": round(1 - (brier / baseline), 6) if baseline else None,
        "bands": _bands(pooled),
        "results": results,
    }


def load_manifest(path: str | Path) -> dict[str, Any]:
    """A corpus manifest: pairs of project and trace, and what the traces are."""

    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document.get("pairs"), list):
        raise ValueError(f"{path} is not a calibration manifest: no 'pairs' list")
    base = Path(path).resolve().parent
    entries = []
    for pair in document["pairs"]:
        project = Path(pair["project"])
        trace = Path(pair["trace"])
        entries.append(
            {
                "project": project if project.is_absolute() else (base / project),
                "trace": trace if trace.is_absolute() else (base / trace),
                "label": pair.get("label") or "",
            }
        )
    return {"kind": document.get("kind") or "synthetic", "pairs": entries}
