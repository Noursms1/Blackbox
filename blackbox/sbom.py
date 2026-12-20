"""CycloneDX SBOM from the dependency inventory the engine already produced.

Phase 0 rule again: nothing is invented here. Every component is a file the
inventory names, every relation is an edge the inventory found, and the document
says where the inventory came from and when the snapshot was taken. If the
engine did not discover a dependency, it is not in the SBOM.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

SPEC_VERSION = "1.5"
BOM_FORMAT = "CycloneDX"


def _fields(item: Any) -> dict[str, Any]:
    if isinstance(item, Mapping):
        return dict(item)
    return {
        "source": getattr(item, "source", None),
        "target": getattr(item, "target", None),
        "dependency_type": getattr(item, "dependency_type", None),
        "language": getattr(item, "language", None),
        "confidence": getattr(item, "confidence", None),
    }


def build_sbom(
    report: Mapping[str, Any],
    *,
    created_at: str = "",
    data_source: str = "blackbox dependency inventory",
) -> dict[str, Any]:
    inventory = [_fields(item) for item in report.get("dependencies") or []]
    product = report.get("product") or {}

    files: dict[str, dict[str, Any]] = {}
    relations: dict[str, set[str]] = {}
    for edge in inventory:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        for path, role in ((source, "source"), (target, "target")):
            if not path:
                continue
            entry = files.setdefault(path, {"path": path, "roles": set(), "languages": set()})
            entry["roles"].add(role)
            if edge.get("language"):
                entry["languages"].add(str(edge["language"]))
        if source and target:
            relations.setdefault(source, set()).add(target)

    components = []
    for path in sorted(files):
        entry = files[path]
        components.append(
            {
                "type": "file",
                "bom-ref": f"file:{path}",
                "name": path,
                "properties": [
                    {"name": "blackbox:inventory_role", "value": ",".join(sorted(entry["roles"]))},
                    {"name": "blackbox:language", "value": ",".join(sorted(entry["languages"])) or "unknown"},
                ],
            }
        )

    document = {
        "bomFormat": BOM_FORMAT,
        "specVersion": SPEC_VERSION,
        "serialNumber": "urn:uuid:" + _uuid_like(report),
        "version": 1,
        "metadata": {
            "timestamp": created_at,
            "tools": [{"vendor": "BLACKBOX", "name": "blackbox", "version": str(product.get("version") or "")}],
            "component": {
                "type": "application",
                "bom-ref": "application:blackbox-analysis",
                "name": "analysed project",
            },
            "properties": [
                {"name": "blackbox:data_source", "value": data_source},
                {"name": "blackbox:snapshot_taken", "value": created_at},
                {"name": "blackbox:inventory_edges", "value": str(len(inventory))},
                {
                    "name": "blackbox:scope_note",
                    "value": (
                        "Components are the files the engine's dependency inventory names. "
                        "No package, version or licence is inferred: the engine does not "
                        "resolve packages, so none is reported."
                    ),
                },
            ],
        },
        "components": components,
        "dependencies": [
            {"ref": f"file:{source}", "dependsOn": [f"file:{target}" for target in sorted(targets)]}
            for source, targets in sorted(relations.items())
        ],
    }
    return document


def _uuid_like(report: Mapping[str, Any]) -> str:
    import hashlib

    payload = json.dumps(
        {"summary": report.get("summary"), "dependencies": len(report.get("dependencies") or [])},
        sort_keys=True,
        default=str,
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"{digest[:8]}-{digest[8:12]}-{digest[12:16]}-{digest[16:20]}-{digest[20:32]}"


def validate_sbom(document: Mapping[str, Any]) -> list[str]:
    """Check the document against the official CycloneDX schema, offline.

    The schema comes from the CycloneDX project's own package, so this is the
    published schema and not a copy of it: a document that passes here passes
    the same check the CycloneDX tooling runs.
    """
    try:
        from cyclonedx.schema import SchemaVersion
        from cyclonedx.validation.json import JsonStrictValidator
    except ImportError:  # pragma: no cover - the extra is optional
        raise RuntimeError(
            "CycloneDX validation needs the 'cyclonedx' extra: "
            "pip install 'blackbox-engineering[sbom]'"
        )
    version = str(document.get("specVersion") or SPEC_VERSION)
    try:
        schema_version = getattr(SchemaVersion, "V" + version.replace(".", "_"))
    except AttributeError:
        return [f"unsupported CycloneDX version {version!r}"]
    error = JsonStrictValidator(schema_version).validate_str(json.dumps(document))
    return [] if error is None else [str(error)]


def write_sbom(report: Mapping[str, Any], output: Path, *, created_at: str = "") -> Path:
    document = build_sbom(report, created_at=created_at)
    problems = validate_sbom(document)
    if problems:
        raise ValueError("the SBOM does not match the CycloneDX schema: " + "; ".join(problems[:3]))
    with output.open("w", encoding="utf-8") as stream:
        json.dump(document, stream, indent=2, ensure_ascii=False)
    return output
