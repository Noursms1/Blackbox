"""Compare two reports, and fail on a movement nothing accounts for.

A change to the engine is supposed to change numbers only when the evidence
behind them changed. This module reads two reports of the same project, matches
their findings and risks, and for every field that moved asks one question: did
the evidence behind it move too? If the evidence is identical and the number is
not, the change is unexplained, and that is what the gate fails on.

It never decides that a change is correct. It decides whether a change was
accounted for, which is the part a machine can hold.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

SCHEMA = "blackbox.compare.v1"

# What a finding's evidence consists of: the place, the text it was read from,
# the statement that was joined, and what a trace could say about it. Two
# findings with the same evidence digest are the same evidence, whatever their
# numbers say.
EVIDENCE_FIELDS = ("excerpt", "statement", "observation_state", "contexts")


def _digest(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _finding_key(item: Mapping[str, Any]) -> str:
    return str(
        item.get("finding_id")
        or f"{item.get('file')}:{item.get('line')}:{item.get('title')}"
    )


def _evidence(item: Mapping[str, Any]) -> dict[str, Any]:
    observation = item.get("observation") or {}
    contexts = item.get("contexts") or []
    return {
        "file": item.get("file"),
        "line": item.get("line"),
        "title": item.get("title"),
        "excerpt": item.get("excerpt"),
        "statement": (item.get("statement") or {}).get("text")
        if isinstance(item.get("statement"), dict)
        else None,
        "observation_state": observation.get("state"),
        "contexts": contexts,
    }


def _finding_index(report: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {_finding_key(item): dict(item) for item in (report.get("probability") or {}).get("items") or []}


def _risk_index(report: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for risk in report.get("risks") or []:
        key = str(risk.get("id") or risk.get("title"))
        index[key] = dict(risk)
    return index


COMPARED_FINDING_FIELDS = ("probability", "claim", "reachability_established", "confidence")
COMPARED_RISK_FIELDS = ("level", "level_status")


def _changed_fields(
    before: Mapping[str, Any], after: Mapping[str, Any], fields: Iterable[str]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for field in fields:
        if before.get(field) == after.get(field):
            continue
        rows.append({"field": field, "before": before.get(field), "after": after.get(field)})
    return rows


def compare(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, Any]:
    """Every movement between two reports, with whether its evidence moved."""

    before_findings = _finding_index(before)
    after_findings = _finding_index(after)
    before_risks = _risk_index(before)
    after_risks = _risk_index(after)

    changes: list[dict[str, Any]] = []
    for key in sorted(set(before_findings) & set(after_findings)):
        old, new = before_findings[key], after_findings[key]
        fields = _changed_fields(old, new, COMPARED_FINDING_FIELDS)
        if not fields:
            continue
        old_evidence, new_evidence = _evidence(old), _evidence(new)
        evidence_changed = _digest(old_evidence) != _digest(new_evidence)
        moved = ", ".join(
            f"{row['field']} {row['before']!r} -> {row['after']!r}" for row in fields
        )
        changes.append(
            {
                "kind": "finding",
                "key": key,
                "file": new.get("file"),
                "line": new.get("line"),
                "changes": fields,
                "evidence_changed": evidence_changed,
                "reason": (
                    "the evidence behind this finding changed: "
                    + ", ".join(
                        name
                        for name in EVIDENCE_FIELDS
                        if old_evidence.get(name) != new_evidence.get(name)
                    )
                    if evidence_changed
                    else "NO EVIDENCE CHANGE: the number moved and the evidence did not"
                ),
                "summary": moved,
            }
        )

    risk_changes: list[dict[str, Any]] = []
    for key in sorted(set(before_risks) & set(after_risks)):
        old, new = before_risks[key], after_risks[key]
        fields = _changed_fields(
            old.get("business_impact") or {}, new.get("business_impact") or {}, COMPARED_RISK_FIELDS
        )
        if not fields:
            continue
        old_facts = json.dumps((old.get("business_impact") or {}).get("owner"), sort_keys=True)
        new_facts = json.dumps((new.get("business_impact") or {}).get("owner"), sort_keys=True)
        old_affected = json.dumps(old.get("affected_components"), sort_keys=True)
        new_affected = json.dumps(new.get("affected_components"), sort_keys=True)
        evidence_changed = (old_facts != new_facts) or (old_affected != new_affected)
        risk_changes.append(
            {
                "kind": "risk",
                "key": key,
                "changes": fields,
                "evidence_changed": evidence_changed,
                "reason": (
                    "the owner facts or the affected files changed"
                    if evidence_changed
                    else "NO EVIDENCE CHANGE: the impact level moved and neither the "
                    "owner facts nor the affected files did"
                ),
                "summary": ", ".join(
                    f"{row['field']} {row['before']!r} -> {row['after']!r}" for row in fields
                ),
            }
        )

    added = sorted(set(after_findings) - set(before_findings))
    removed = sorted(set(before_findings) - set(after_findings))
    unexplained = [row for row in changes + risk_changes if not row["evidence_changed"]]

    return {
        "schema": SCHEMA,
        "findings": {
            "before": len(before_findings),
            "after": len(after_findings),
            "added": added,
            "removed": removed,
            "changed": changes,
        },
        "risks": {"before": len(before_risks), "after": len(after_risks), "changed": risk_changes},
        "gate": {
            "passed": not unexplained,
            "unexplained": len(unexplained),
            "explained": len(changes) + len(risk_changes) - len(unexplained),
            "note": (
                "a movement with no evidence change fails the gate; a movement "
                "whose evidence changed is reported and passes"
            ),
        },
    }


def load_report(path: str | Path) -> dict[str, Any]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict) or "probability" not in document:
        raise ValueError(f"{path} is not a blackbox report: no probability section")
    return document


def compare_files(before_path: str | Path, after_path: str | Path) -> dict[str, Any]:
    return compare(load_report(before_path), load_report(after_path))
