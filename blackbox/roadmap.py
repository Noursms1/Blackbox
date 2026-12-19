from __future__ import annotations

from typing import Any, Iterable

from blackbox.models import FileRecord


def _item(
    phase_id: str,
    number: int,
    title: str,
    why: str,
    files: Iterable[str],
    evidence_required: list[str],
    exit_criteria: str,
    source: str,
    *,
    risk_ids: Iterable[str] = (),
    finding_ids: Iterable[str] = (),
    risk_not_applicable: str = "",
) -> dict[str, Any]:
    return {
        "id": f"{phase_id}-{number}",
        "title": title,
        "why": why,
        "files": sorted({path for path in files if path}),
        "evidence_required": evidence_required,
        "exit_criteria": exit_criteria,
        "source": source,
        "risk_ids": sorted({risk_id for risk_id in risk_ids if risk_id}),
        "finding_ids": sorted({finding_id for finding_id in finding_ids if finding_id}),
        "risk_not_applicable": risk_not_applicable,
    }


def build_roadmap(
    *,
    risks: list[dict[str, Any]],
    compatibility: list[dict[str, Any]],
    system: dict[str, Any],
    files: list[FileRecord],
) -> dict[str, Any]:
    """Phases and work items generated from what the analysis actually found."""

    findings_to_risks: dict[str, list[str]] = {}
    for risk in risks:
        for finding_id in risk.get("finding_ids") or []:
            findings_to_risks.setdefault(str(finding_id), []).append(
                str(risk.get("id") or "")
            )

    phases: list[dict[str, Any]] = []
    screens = system.get("screens") or []
    tables = system.get("data_model") or []
    legacy_files = [record.path for record in files if record.legacy]

    items: list[dict[str, Any]] = []
    if legacy_files:
        items.append(
            _item(
                "P1", 1,
                "Capture a reproducible runtime baseline",
                "Every later comparison depends on a recorded starting state.",
                legacy_files,
                [
                    "build or deployment steps that reproduce the current system",
                    "the runtime versions and components it loads",
                ],
                "The current system runs from a recorded procedure on a clean machine.",
                "legacy files",
                risk_not_applicable=(
                    "Not a risk fix: this action records the system as it behaves "
                    "today, before anything changes."
                ),
            )
        )
    for screen in screens:
        items.append(
            _item(
                "P1", len(items) + 1,
                f"Capture the behaviour of {screen['name'] or screen['file']}",
                f"Screen '{screen.get('caption') or screen['name']}' must be reproducible before it is replaced.",
                [screen["file"]],
                [
                    "one scenario per event handler with input and expected output",
                    "the data state before and after the scenario",
                ],
                "The screen's scenarios pass against the current system.",
                f"screen: {screen['file']}",
                risk_not_applicable=(
                    "Not a risk fix: this action records the screen's behaviour "
                    "so a replacement can be compared against it."
                ),
            )
        )
    if items:
        phases.append(
            {
                "id": "P1",
                "name": "Baseline before change",
                "objective": "Record what the system does today so every later change can be compared.",
                "items": items,
            }
        )

    items = []
    for risk in risks:
        if risk.get("category") not in {"security", "integrity", "secret"}:
            continue
        evidence = risk.get("evidence") or []
        items.append(
            _item(
                "P2", len(items) + 1,
                risk["title"],
                str(risk.get("consequence", "")),
                risk.get("affected_components") or [],
                [
                    f"{item.get('file')}:{item.get('line')} no longer matches the pattern"
                    for item in evidence[:10]
                ]
                or ["the affected code no longer carries the risk"],
                "The finding is gone from a fresh analysis and the behaviour it protected is unchanged.",
                f"risk {risk.get('id', '')}".strip(),
                risk_ids=[str(risk.get("id") or "")],
                finding_ids=list(risk.get("finding_ids") or []),
            )
        )
    if items:
        phases.append(
            {
                "id": "P2",
                "name": "Contain security and integrity risk",
                "objective": "Remove the ways the system can lose or expose data before anything is rebuilt.",
                "items": items,
            }
        )

    by_technology: dict[str, list[dict[str, Any]]] = {}
    for finding in compatibility:
        by_technology.setdefault(str(finding["technology"]), []).append(finding)
    items = []
    for technology in sorted(by_technology):
        findings = by_technology[technology]
        items.append(
            _item(
                "P3", len(items) + 1,
                f"Remove the {technology} dependency",
                f"{len(findings)} finding(s) tie the system to {technology}: "
                + ", ".join(str(finding["id"]) for finding in findings[:10]),
                [str(finding["evidence"]["file"]) for finding in findings],
                [
                    f"{finding['id']} {finding['evidence']['file']}:{finding['evidence']['line']} "
                    f"no longer reports {finding['title']}"
                    for finding in findings[:10]
                ],
                f"No compatibility finding for {technology} remains, and the replacement is proven on the baseline.",
                f"technology: {technology}",
                finding_ids=[str(finding["id"]) for finding in findings],
                risk_ids=sorted(
                    {
                        risk_id
                        for finding in findings
                        for risk_id in findings_to_risks.get(str(finding["id"]), [])
                    }
                ),
                risk_not_applicable=(
                    ""
                    if any(
                        findings_to_risks.get(str(finding["id"]))
                        for finding in findings
                    )
                    else "Not a risk fix: no risk names these compatibility findings."
                ),
            )
        )
    if items:
        phases.append(
            {
                "id": "P3",
                "name": "Break the platform coupling",
                "objective": "Remove what stops the system running on a supported platform.",
                "items": items,
            }
        )

    items = []
    for table in tables:
        items.append(
            _item(
                "P4", len(items) + 1,
                f"Rebuild the {table['name']} data path",
                f"{len(table['columns'])} columns declared in {table['file']}.",
                [table["file"]],
                [
                    "the columns, keys and references of the table as they exist today",
                    "row counts and the queries that read and write it",
                ],
                "Every read and write of the table goes through the new path and matches the baseline.",
                f"table: {table['name']}",
                risk_not_applicable=(
                    "Not a risk fix: this action rebuilds the data path, and no "
                    "risk names this table on its own."
                ),
            )
        )
    if items:
        phases.append(
            {
                "id": "P4",
                "name": "Rebuild the data layer",
                "objective": "Move the stored data and its access behind a supported layer.",
                "items": items,
            }
        )

    items = []
    for screen in screens:
        items.append(
            _item(
                "P5", len(items) + 1,
                f"Replace {screen['name'] or screen['file']}",
                f"{len(screen.get('controls') or [])} controls and "
                f"{len(screen.get('handlers') or [])} handlers.",
                [screen["file"]],
                [
                    "the controls and handlers listed in the system overview",
                    "the baseline scenarios for this screen",
                ],
                "The replacement screen passes the baseline scenarios for every handler.",
                f"screen: {screen['file']}",
                risk_not_applicable=(
                    "Not a risk fix: this action replaces the screen, and no risk "
                    "names this screen on its own."
                ),
            )
        )
    if items:
        phases.append(
            {
                "id": "P5",
                "name": "Replace the screens",
                "objective": "Rebuild the user interface on a supported platform.",
                "items": items,
            }
        )

    items = []
    if phases:
        items.append(
            _item(
                "P6", 1,
                "Compare every baseline scenario against the rebuilt system",
                "Equivalence is the only proof that the rebuild preserved behaviour.",
                legacy_files,
                ["one comparison result per baseline scenario"],
                "Every scenario matches, or each difference is recorded and accepted.",
                "baseline scenarios",
                risk_not_applicable=(
                    "Not a risk fix: this action proves equivalence against the baseline."
                ),
            )
        )
        items.append(
            _item(
                "P6", 2,
                "Retire the legacy runtime",
                "The old runtime stays available until the comparison is signed off.",
                legacy_files,
                ["the signed comparison report", "the rollback procedure"],
                "The legacy runtime is no longer required to run the business.",
                "legacy files",
                risk_not_applicable=(
                    "Not a risk fix: this action retires the old runtime after the "
                    "comparison is signed off."
                ),
            )
        )
        phases.append(
            {
                "id": "P6",
                "name": "Verify and retire",
                "objective": "Prove equivalence and switch off the old system.",
                "items": items,
            }
        )

    # An action is a work item that fixes a named risk. Work items that fix no
    # risk keep their phase id and say so; they are not given an action id, so
    # every A-### in the report points at the risk it fixes.
    actions: list[dict[str, Any]] = []
    for phase in phases:
        for item in phase["items"]:
            if not item["risk_ids"]:
                item["action_id"] = None
                continue
            actions.append(
                {
                    "action_id": f"A-{len(actions) + 1:03d}",
                    "phase_id": phase["id"],
                    "title": item["title"],
                    "source": item["source"],
                    "risk_ids": item["risk_ids"],
                    "finding_ids": item["finding_ids"],
                    "risk_not_applicable": item["risk_not_applicable"],
                }
            )
            item["action_id"] = actions[-1]["action_id"]

    return {
        "phases": phases,
        "actions": actions,
        "work_items": sum(len(phase["items"]) for phase in phases),
        "action_count": len(actions),
    }
