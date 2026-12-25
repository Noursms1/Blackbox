from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from blackbox import __version__ as BLACKBOX_VERSION
from blackbox.ledger.mapping import redact_secret
from blackbox.ledger.reasons import get_reason_def, ReasonCode

CSV_COLUMNS = [
    "id",
    "project",
    "file_path",
    "reason_code",
    "title",
    "severity",
    "exposure",
    "centrality",
    "confidence",
    "priority_score",
    "status",
    "owner",
    "first_seen_scan",
    "last_seen_scan",
    "last_line",
    "last_excerpt",
    "identity_scheme",
    "identity_shape",
    "identity_status",
    "identity_occurrences",
    # A ledger item is a fact about a scan, and a scan that recorded neither the
    # engine commit nor the tree manifest cannot claim a measurement. The item
    # carries the state it resolves to, so a reader of the CSV knows which rows
    # rest on a measurement and which are marked unverified and why.
    "provenance_id",
    "provenance_state",
    "provenance_reason",
]

DEFAULT_EXPORT_EXCLUDE = {"CLOSED", "FILE_REMOVED"}


def _safe_excerpt(value: str | None) -> str:
    return redact_secret(value or "")


def _provenance_fields(item: dict[str, Any]) -> dict[str, str]:
    """The provenance an item carries, or the reason it carries none.

    The scan tables record no engine commit and no tree manifest, so an item
    cannot reference a measurement entry today. It says so, in the words the
    report uses, instead of leaving the column empty.
    """

    provenance_id = str(item.get("provenance_id") or "")
    if provenance_id:
        return {
            "provenance_id": provenance_id,
            "provenance_state": str(item.get("provenance_state") or "measured_this_run"),
            "provenance_reason": str(item.get("provenance_reason") or ""),
        }
    return {
        "provenance_id": "",
        "provenance_state": "unverified",
        "provenance_reason": "scan_provenance_not_recorded",
    }


def _item_row(item: dict[str, Any], project: str) -> dict[str, Any]:
    return {
        "id": int(item["id"]),
        "project": project,
        "file_path": str(item.get("path", "")),
        "reason_code": str(item["reason_code"]),
        "title": str(item["title"]),
        "severity": int(item["severity"]),
        "exposure": int(item["exposure"]),
        "centrality": int(item["centrality"]),
        "confidence": float(item["confidence"]),
        "priority_score": float(item["priority_score"]),
        "status": str(item["status"]),
        "owner": item.get("owner") or "",
        "first_seen_scan": int(item["first_seen_scan"]),
        "last_seen_scan": int(item["last_seen_scan"]),
        "last_line": item.get("last_line") if item.get("last_line") is not None else "",
        "last_excerpt": _safe_excerpt(item.get("last_excerpt")),
        "identity_scheme": str(item.get("identity_scheme") or ""),
        "identity_shape": str(item.get("identity_shape") or ""),
        "identity_status": str(item.get("identity_status") or ""),
        "identity_occurrences": int(item.get("identity_occurrences") or 1),
        **_provenance_fields(item),
    }


def _sorted_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        items,
        key=lambda r: (
            -float(r.get("priority_score", 0)),
            str(r.get("path", "")),
            str(r.get("reason_code", "")),
            int(r.get("id", 0)),
        ),
    )


def export_csv(items: list[dict[str, Any]], *, project: str, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [_item_row(i, project) for i in _sorted_items(items)]
    # Exclude closed/file_removed by default
    rows = [r for r in rows if r["status"] not in DEFAULT_EXPORT_EXCLUDE]
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def export_json(
    items: list[dict[str, Any]],
    *,
    project: str,
    out: Path,
    exported_at: str,
    filters: dict[str, Any] | None = None,
) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [_item_row(i, project) for i in _sorted_items(items)]
    rows = [r for r in rows if r["status"] not in DEFAULT_EXPORT_EXCLUDE]
    payload = {
        "blackbox_version": BLACKBOX_VERSION,
        "schema_version": 1,
        "project": project,
        "exported_at": exported_at,
        "filters": filters or {},
        "items": rows,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _sarif_level(severity: int) -> str:
    if severity >= 4:
        return "error"
    if severity == 3:
        return "warning"
    return "note"


def export_sarif(
    items: list[dict[str, Any]],
    *,
    project: str,
    out: Path,
    tool_version: str = "0.4.0",
) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [_item_row(i, project) for i in _sorted_items(items)]
    rows = [r for r in rows if r["status"] not in DEFAULT_EXPORT_EXCLUDE]

    # Rules from actual reason codes present.
    reason_codes = sorted({str(r["reason_code"]) for r in rows})
    rules = []
    for code in reason_codes:
        try:
            d = get_reason_def(code)
            desc = d.description
            name = d.title
        except Exception:
            desc = code
            name = code
        rules.append(
            {
                "id": code,
                "name": name.replace(" ", ""),
                "shortDescription": {"text": name},
                "fullDescription": {"text": desc},
                "defaultConfiguration": {"level": _sarif_level(5 if code in {"DEP-VULN", "SEC-INJECT", "SEC-SECRET"} else 3)},
            }
        )

    # Better: determine level from actual max severity for that reason in results? but keep simple.
    # Use reason default severity.
    rule_level = {}
    for code in reason_codes:
        try:
            rule_level[code] = _sarif_level(get_reason_def(code).default_severity)
        except Exception:
            rule_level[code] = "warning"
    for rule in rules:
        rule["defaultConfiguration"]["level"] = rule_level.get(rule["id"], "warning")

    results = []
    for row in rows:
        loc = {
            "physicalLocation": {
                "artifactLocation": {"uri": row["file_path"]},
            }
        }
        if row["last_line"] != "" and row["last_line"] is not None:
            loc["physicalLocation"]["region"] = {"startLine": int(row["last_line"])}
        # Find fingerprint from original item
        fp = ""
        for it in items:
            if int(it["id"]) == int(row["id"]):
                fp = str(it.get("fingerprint", ""))
                break
        message = _safe_excerpt(row["last_excerpt"]) or row["title"]
        results.append(
            {
                "ruleId": row["reason_code"],
                "level": _sarif_level(int(row["severity"])),
                "message": {"text": message[:500]},
                "locations": [loc],
                "partialFingerprints": {"blackboxFingerprint/v1": fp},
                # SARIF has nowhere to put a block, so the result carries the id
                # and, when the id would not resolve, the state and the reason.
                "properties": {
                    "provenanceId": row["provenance_id"],
                    "provenanceState": row["provenance_state"],
                    "provenanceReason": row["provenance_reason"],
                },
            }
        )

    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "BLACKBOX",
                        "version": tool_version,
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }
    out.write_text(json.dumps(sarif, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
