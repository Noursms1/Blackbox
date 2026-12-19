"""A probability estimate per finding, and the score it would produce.

Nothing in this module changes a severity, a band or a risk. It produces a
before/after number for a reader to review, and it says plainly when the
evidence needed for an estimate is not there.

Two things are kept apart on purpose:

* probability - how likely the stated problem is to be real and to bite;
* confidence - how much the evidence behind that estimate is worth.

A problem can be highly likely while our confidence in the estimate is low
because little evidence was available, and the table says so in both columns.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from blackbox.scoring import centrality_for, exposure_for, priority_score

METHOD = (
    "Each finding keeps the score it has today (severity x exposure x centrality "
    "x the detector's confidence). The proposed score applies the same severity, "
    "exposure and centrality with an estimated probability in place of the "
    "detector's confidence. Severity is never changed here, probability never "
    "enters a priority band, and a finding whose evidence is not available gets "
    "no estimate at all rather than a low one."
)

SEVERITY_VALUE = {"high": 5, "medium": 3, "low": 2}

QUOTED = re.compile(r'"[^"]{6,}"')
PLACEHOLDER = re.compile(
    r"(example|changeme|change_me|your[_-]|placeholder|<[^>]{1,20}>|x{4,})", re.I
)
CONTROL_REF = re.compile(r"&\s*(txt|Me\.|cbo|lst|Text|Request|QueryString)", re.I)
CREDENTIAL = re.compile(
    r"(password|passwd|pwd|user\s*id|uid|api[_-]?key|token|secret)\s*=\s*[^\s;]{3,}",
    re.I,
)
FORMAT_DECL = re.compile(r"^(VERSION\s+\d|Type=Exe|Object=|Begin\s+VB\.)", re.I)
OLD_API = re.compile(
    r"Declare\s+(?:Function|Sub)|New\s+ADODB\.|CreateObject\(|msvbvm60|MSVBVM60", re.I
)
UNAVAILABLE = ("The analysed text", "Line ", "no analysed text")


def _evidence_signals(excerpt: str) -> dict[str, Any]:
    """What the cited line itself shows, and nothing about the finding's type."""

    text = (excerpt or "").strip()
    if not text or text.startswith(UNAVAILABLE):
        return {
            "available": False,
            "direct": False,
            "literal": False,
            "placeholder": False,
            "notes": [],
        }

    notes: list[str] = []
    placeholder = bool(PLACEHOLDER.search(text))
    credential = bool(CREDENTIAL.search(text)) and not placeholder
    control = bool(CONTROL_REF.search(text))
    old_api = bool(OLD_API.search(text))
    format_decl = bool(FORMAT_DECL.search(text))

    if credential:
        notes.append("the cited line assigns a credential-like value")
    if control:
        notes.append("a value the user controls is concatenated into the statement")
    if old_api:
        notes.append("the call into the old runtime or COM object is visible")
    if format_decl:
        notes.append("the cited line is the file's own format declaration")
    if placeholder:
        notes.append("the cited value reads as a placeholder, so it may not be live")
    if not notes:
        notes.append("the cited line is visible but shows no construct by itself")

    return {
        "available": True,
        "direct": control or old_api or credential,
        "format": format_decl,
        "placeholder": placeholder,
        "notes": notes,
    }


def _reachable_files(
    screens: Iterable[Mapping[str, Any]], dependencies: Iterable[Any]
) -> set[str]:
    forward: dict[str, set[str]] = {}
    for dependency in dependencies:
        forward.setdefault(dependency.source, set()).add(dependency.target)

    reached: set[str] = set()
    for screen in screens:
        start = str(screen.get("file") or "")
        if not start:
            continue
        reached.add(start)
        stack = [start]
        seen = {start}
        while stack:
            node = stack.pop()
            for neighbour in forward.get(node, set()):
                if neighbour not in seen:
                    seen.add(neighbour)
                    stack.append(neighbour)
                    reached.add(neighbour)
    return reached


def estimate(
    *,
    finding: Mapping[str, Any],
    severity_value: int,
    detector_confidence: float,
    excerpt: str,
    reachable: bool,
    repeats: int,
    occurrence_count: int,
    method_note: str,
) -> dict[str, Any]:
    """One row of the before/after table."""

    signals = _evidence_signals(excerpt)
    basis: list[str] = []

    if not signals["available"]:
        basis.append(
            "the analysed text of this line is not available, so probability "
            "cannot be estimated from evidence"
        )
        return {
            "probability": None,
            "confidence": 0.0,
            "status": "unknown",
            "basis": basis,
            "change": "unknown",
            "change_reason": (
                "No estimate: the evidence needed to judge probability is not in "
                "the analysed text. It is not treated as medium or low."
            ),
        }

    if signals["direct"]:
        probability = 0.9
    elif signals["format"]:
        probability = 0.8
    else:
        probability = 0.6
    basis.extend(signals["notes"])

    if reachable:
        probability = min(0.95, probability + 0.05)
        basis.append("the file is reachable from a screen or the startup path")
    else:
        basis.append("no screen or startup path reaches the file")

    if repeats > 1 or occurrence_count > 1:
        probability = min(0.95, probability + 0.03)
        basis.append(
            f"the same pattern appears {max(repeats, occurrence_count)} times in "
            "this project, so it is not a stray line"
        )

    probability = round(probability, 2)

    if signals["direct"] and reachable and (repeats > 1 or occurrence_count > 1):
        confidence = 0.85
    elif signals["direct"]:
        confidence = 0.7
    elif signals["format"]:
        confidence = 0.6
    else:
        confidence = 0.45
    if signals["placeholder"]:
        confidence = round(max(0.3, confidence - 0.15), 2)
    basis.append(f"detector method: {method_note}")

    if probability > detector_confidence + 1e-9:
        change = "rose"
        reason = (
            f"Probability {probability} is higher than the detector's confidence "
            f"in the match ({detector_confidence}): the cited code shows the "
            "problem itself, so the score rises."
        )
    elif probability < detector_confidence - 1e-9:
        change = "fell"
        reason = (
            f"Probability {probability} is lower than the detector's confidence "
            f"in the match ({detector_confidence}): the evidence leaves room for "
            "the problem not to bite, so the score falls."
        )
    else:
        change = "unchanged"
        reason = (
            f"Probability {probability} equals the detector's confidence in the "
            f"match ({detector_confidence}), so the score does not move."
        )

    return {
        "probability": probability,
        "confidence": confidence,
        "status": "estimated",
        "basis": basis,
        "change": change,
        "change_reason": reason,
    }


def build_probability_view(
    *,
    findings: list[dict[str, Any]],
    risks: list[dict[str, Any]],
    priorities: Mapping[str, Any],
    files: Iterable[Any],
    dependencies: Iterable[Any],
    system: Mapping[str, Any],
    excerpts: Mapping[tuple[str, Any], str] | None = None,
) -> dict[str, Any]:
    """The before/after table, its counts, and worked examples."""

    file_list = list(files)
    dependency_list = list(dependencies)
    by_path = {record.path: record for record in file_list}

    from collections import Counter

    in_degree = Counter(
        dependency.target
        for dependency in dependency_list
        if dependency.target in by_path
    )
    in_degree_map = dict(in_degree)

    scored = {
        (item["file"], item["line"], item["finding"]): item
        for item in (priorities.get("items") or [])
    }
    risk_by_id = {risk["id"]: risk for risk in risks}
    reachable = _reachable_files(system.get("screens") or [], dependency_list)
    title_counts = Counter(str(finding.get("title") or "") for finding in findings)
    excerpts = excerpts or {}

    rows: list[dict[str, Any]] = []
    for finding in findings:
        path = str(finding.get("file") or "")
        line = finding.get("line")
        title = str(finding.get("title") or "")
        record = by_path.get(path)
        language = record.language if record else "Unknown"
        category = record.category if record else "unknown"
        exposure = exposure_for(language, category)
        centrality = centrality_for(path, in_degree_map)

        current = scored.get((path, line, title))
        if current is not None:
            severity_value = int(current["severity_value"])
            detector_confidence = float(current["confidence"])
            exposure = int(current["exposure"])
            centrality = int(current["centrality"])
            current_score = float(current["score"])
            method_note = "the compatibility rule that matched this line"
            occurrence_count = int(current.get("occurrences") or 1)
        else:
            risk_ids = finding.get("risk_ids") or []
            risk = risk_by_id.get(risk_ids[0]) if risk_ids else None
            severity = str((risk or {}).get("severity") or finding.get("severity") or "medium")
            severity_value = SEVERITY_VALUE.get(severity.lower(), 3)
            detector_confidence = float((risk or {}).get("confidence") or 0.0)
            current_score = priority_score(
                severity_value, exposure, centrality, detector_confidence
            )
            method_note = "the risk rule that raised this evidence"
            occurrence_count = 1

        excerpt = str(finding.get("excerpt") or "") or excerpts.get((path, line), "")
        estimate_row = estimate(
            finding=finding,
            severity_value=severity_value,
            detector_confidence=round(detector_confidence, 2),
            excerpt=excerpt,
            reachable=path in reachable,
            repeats=title_counts.get(title, 1),
            occurrence_count=occurrence_count,
            method_note=method_note,
        )

        if estimate_row["probability"] is None:
            proposed_score = None
        else:
            proposed_score = priority_score(
                severity_value, exposure, centrality, estimate_row["probability"]
            )

        rows.append(
            {
                "finding_id": finding["id"],
                "title": title,
                "file": path,
                "line": line,
                "severity": finding.get("severity"),
                "severity_value": severity_value,
                "exposure": exposure,
                "centrality": centrality,
                "current_score": current_score,
                "probability": estimate_row["probability"],
                "confidence": estimate_row["confidence"],
                "status": estimate_row["status"],
                "proposed_score": proposed_score,
                "change": estimate_row["change"],
                "change_reason": estimate_row["change_reason"],
                "basis": estimate_row["basis"],
            }
        )

    counts = Counter(row["change"] for row in rows)
    summary = {
        "findings": len(rows),
        "unchanged": counts.get("unchanged", 0),
        "rose": counts.get("rose", 0),
        "fell": counts.get("fell", 0),
        "could_not_estimate": counts.get("unknown", 0),
        "severity_changed": 0,
        "bands_changed": 0,
    }

    def _example(change: str) -> dict[str, Any] | None:
        candidates = [row for row in rows if row["change"] == change]
        if not candidates:
            return None
        if change == "unknown":
            return candidates[0]
        return max(
            candidates,
            key=lambda row: abs(
                float(row["proposed_score"] or 0) - float(row["current_score"])
            ),
        )

    examples = {
        "rose": _example("rose"),
        "fell": _example("fell"),
        "unknown": _example("unknown"),
        "unchanged": _example("unchanged"),
    }

    return {"method": METHOD, "summary": summary, "items": rows, "examples": examples}
