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
) -> dict[str, Any]:
    return {
        "id": f"{phase_id}-{number}",
        "title": title,
        "why": why,
        "files": sorted({path for path in files if path}),
        "evidence_required": evidence_required,
        "exit_criteria": exit_criteria,
        "source": source,
    }


def build_roadmap(
    *,
    risks: list[dict[str, Any]],
    compatibility: list[dict[str, Any]],
    system: dict[str, Any],
    files: list[FileRecord],
) -> dict[str, Any]:
    """Phases and work items generated from what the analysis actually found."""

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
                f"risk: {risk.get('id', '')} {risk['title']}".strip(),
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
                f"technology: {technology} ({', '.join(str(f['id']) for f in findings)})",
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

    return {
        "phases": phases,
        "work_items": sum(len(phase["items"]) for phase in phases),
    }
