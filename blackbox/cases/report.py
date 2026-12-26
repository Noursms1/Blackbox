"""The case report: what a run says, and the code it exits with.

The report is the whole answer. Every verdict names its rule, its evidence split
four ways, the temporal scope it was judged in and the assumption it makes; every
refusal names what was refused. A run that cannot read the case exits 2 and prints
a refusal, never a scan.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from blackbox import __version__
from blackbox.cases import rules
from blackbox.cases.adjudicate import adjudicate
from blackbox.cases.model import CaseDocument, CaseRefused, load_case

SCHEMA = "blackbox.evidence_case.v1"


def _header(case: CaseDocument | None, evidence_items: int = 0) -> dict[str, Any]:
    return {
        "case_id": case.case_id if case else None,
        "evidence_class": case.evidence_class if case else None,
        "claims": len(case.claims) if case else 0,
        "evidence_items": evidence_items,
        "rule_set": rules.RULESET,
        "rule_set_sha256": rules.RULE_SET_SHA256,
        "engine": __version__,
        "inputs": case.files if case else [],
    }


def _counts(claims: int, answered: int, refused: int, items: int, evidence_refused: int) -> dict:
    return {
        "claims": claims,
        "answered": answered,
        "refused": refused,
        "evidence_items": items,
        "evidence_refused": evidence_refused,
    }


def build_refused(refusal: str, reason: str) -> dict:
    """A case that could not be read: refused by name, with no verdicts."""

    return {
        "schema": SCHEMA,
        "case": _header(None),
        "counts": _counts(0, 0, 0, 0, 0),
        "verdicts": [],
        "refusals": [{"refusal": refusal, "reason": reason}],
    }


def build_report(case: CaseDocument) -> dict:
    verdicts, refusals = adjudicate(case)
    claim_refusals = [row for row in refusals if row.get("claim_id")]
    evidence_refusals = [row for row in refusals if row.get("evidence_id")]
    return {
        "schema": SCHEMA,
        "case": _header(case, len(case.evidence)),
        "counts": _counts(
            len(case.claims), len(verdicts), len(claim_refusals), len(case.evidence),
            len(evidence_refusals),
        ),
        "verdicts": verdicts,
        "refusals": refusals,
    }


def exit_code(report: dict) -> int:
    """0 answered, 4 any claim refused, 2 the input itself was broken."""

    if any(row.get("refusal") in ("malformed_case", "ambiguous_input") for row in report["refusals"]):
        return 2
    if report["counts"]["refused"]:
        return 4
    return 0


def run(path: Path) -> tuple[dict, int]:
    try:
        case = load_case(path)
    except CaseRefused as error:
        report = build_refused(error.refusal, error.reason)
        return report, 2
    report = build_report(case)
    return report, exit_code(report)


def render_text(report: dict) -> str:
    """The same answer for a reader, with the fields that carry the verdict."""

    case = report["case"]
    counts = report["counts"]
    lines = [f"BLACKBOX v{case.get('engine')} - evidence case"]
    if case.get("case_id"):
        lines.append(f"Case: {case['case_id']} ({case.get('evidence_class')})")
    lines.append(
        f"Claims: {counts['claims']}, answered {counts['answered']}, refused {counts['refused']}"
    )
    lines.append(
        f"Evidence: {counts['evidence_items']} items, {counts['evidence_refused']} refused"
    )
    lines.append(f"Rule set: {case['rule_set']} ({case['rule_set_sha256'][:16]}...)")
    for row in report["verdicts"]:
        lines.append("")
        lines.append(f"{row['claim_id']}  {row['verdict_text']}  [{row['temporal_basis']}]")
        lines.append(f"  rule: {row['rule_id']}")
        if row["evidence_for"]:
            lines.append(f"  for: {', '.join(row['evidence_for'])}")
        if row["evidence_against"]:
            lines.append(f"  against: {', '.join(row['evidence_against'])}")
        if row["evidence_refused"]:
            lines.append(f"  refused: {', '.join(row['evidence_refused'])}")
        for gap in row["temporal_scope"].get("continuity") or []:
            lines.append(
                f"  continuity {gap['evidence_id']}: checks {gap['check_before']} and "
                f"{gap['check_after']}, gap {gap['gap_hours']:g} h within the "
                f"{gap['bound_hours']}-hour bound, result {gap['result']}"
            )
        for item in row["missing_measurements"]:
            lines.append(f"  missing {item['predicate']}: {item['measurement']}")
        for line in row["assumptions"]:
            lines.append(f"  assumption: {line}")
    for row in report["refusals"]:
        if row.get("claim_id"):
            lines.append(f"")
            lines.append(f"{row['claim_id']}  refused: {row['refusal']}")
            lines.append(f"  {row['reason']}")
        elif row.get("evidence_id"):
            lines.append(f"Evidence {row['evidence_id']} refused: {row['refusal']} ({row['reason']})")
        else:
            lines.append(f"Refused: {row['refusal']}")
            lines.append(f"  {row['reason']}")
    return "\n".join(lines)


def write(report: dict, out: Path) -> list[Path]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "evidence_case.json"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    text_path = out / "evidence_case.txt"
    text_path.write_text(render_text(report) + "\n", encoding="utf-8")
    return [json_path, text_path]
