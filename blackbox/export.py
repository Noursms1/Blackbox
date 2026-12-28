"""A versioned export of a report, above the engine and independent of it.

Phase 0 rule: the analysis engine is not touched. This module reads a report
document that the engine already produced and restates it in a stable, versioned
form that other tools can consume: findings with content-addressed ids, the
evidence behind them with hashes, the call graph, provenance and the claim
vocabulary.

Nothing here invents a finding, an edge or a version. Every field either copies
a value the report already carries or is a hash of one, so an export can always
be checked against the report it came from.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

# Two versions are live and both are readable. A report that carries a
# provenance block is exported under v2, where every number references an entry;
# a report from an engine that predates the block is exported under v1 unchanged,
# because a version is not something an exporter may assign retroactively. The
# reader says which one it read, in `schema_read_as`.
SCHEMA_ID = "blackbox.export/v2"
SCHEMA_VERSION = "2.0.0"
SCHEMA_PATH = Path(__file__).with_name("schema") / "export-v2.json"

LEGACY_SCHEMA_ID = "blackbox.export/v1"
LEGACY_SCHEMA_VERSION = "1.0.0"
LEGACY_SCHEMA_PATH = Path(__file__).with_name("schema") / "export-v1.json"

SCHEMAS = {
    SCHEMA_ID: SCHEMA_PATH,
    LEGACY_SCHEMA_ID: LEGACY_SCHEMA_PATH,
}

# One source for the words and their meanings, shared with the engine and with
# the advisory layer, so the export cannot describe a word differently from the
# report that produced it.
from blackbox.claims import VOCABULARY as CLAIM_VOCABULARY  # noqa: E402


def _sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _text_sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def finding_id(file: str, line: Any, title: str, excerpt_hash: str) -> str:
    """A finding's identity is its content, not its position in a list.

    Two exports of the same results give the same id; adding a finding does not
    renumber the others.
    """
    return "BF-" + _sha256([file, line, title, excerpt_hash])[:16]


def _items(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        return [item for item in value.values() if isinstance(item, dict)]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return []


def _evidence_records(report: Mapping[str, Any]) -> dict[tuple[str, Any, str], dict[str, Any]]:
    """Every evidence entry a risk cites, keyed by file, line and the risk.

    Two risks can cite the same line for different reasons; collapsing them
    would lose one of them, so the risk is part of the key.
    """
    records: dict[tuple[str, Any, str], dict[str, Any]] = {}
    for risk in report.get("risks") or []:
        for entry in risk.get("evidence") or []:
            key = (str(entry.get("file")), entry.get("line"), str(risk.get("title") or ""))
            record = records.setdefault(
                key,
                {
                    "file": key[0],
                    "line": key[1],
                    "excerpt": entry.get("excerpt") or "",
                    "uses": entry.get("uses") or [],
                    "risk": risk.get("title"),
                    "citations": 0,
                },
            )
            # The report can cite the same line twice for one risk. That
            # repetition is information, so it is counted rather than dropped.
            record["citations"] += 1
    return records


EXPORT_MODES = ("compact", "self-contained")


def build_export(
    report: Mapping[str, Any],
    *,
    input_label: str = "",
    exported_at: str = "",
    mode: str = "compact",
) -> dict[str, Any]:
    """Restate a report as the versioned export document.

    `compact` (the default) references the report's occurrence table, so the
    document stays small and one resolver reads contexts everywhere.
    `self-contained` embeds the occurrences, so the document can be read without
    the report. Both describe the same findings; a test resolves both and
    compares them.
    """
    if mode not in EXPORT_MODES:
        raise ValueError(f"unknown export mode {mode!r}; expected one of {EXPORT_MODES}")
    product = report.get("product") or {}
    evidence = _evidence_records(report)
    # The probability view is the engine's own per-finding estimate; the export
    # copies it rather than recomputing anything.
    estimates = {
        item.get("finding_id"): item
        for item in ((report.get("probability") or {}).get("items") or [])
    }
    findings: list[dict[str, Any]] = []
    seen: set[str] = set()

    for item in _items(report.get("findings")) or _items((report.get("evidence_index") or {}).get("findings")):
        file = str(item.get("file") or "")
        line = item.get("line")
        title = str(item.get("title") or "")
        record = next(
            (
                value
                for key, value in evidence.items()
                if key[0] == file and key[1] == line
            ),
            {},
        )
        excerpt_hash = _text_sha256(str(record.get("excerpt") or ""))
        identifier = finding_id(file, line, title, excerpt_hash)
        base, suffix = identifier, 1
        while identifier in seen:  # two identical findings stay two findings
            suffix += 1
            identifier = f"{base}-{suffix}"
        seen.add(identifier)
        findings.append(
            {
                "finding_id": identifier,
                "engine_id": item.get("id"),
                "title": title,
                "file": file,
                "line": line,
                "severity": item.get("severity"),
                "category": item.get("category"),
                "source": item.get("source"),
                "risk_ids": list(item.get("risk_ids") or []),
                "evidence_sha256": excerpt_hash,
                "claim": (estimates.get(item.get("id")) or {}).get("claim"),
                "probability": (estimates.get(item.get("id")) or {}).get("probability"),
                "context_count": (estimates.get(item.get("id")) or {}).get("context_count"),
                "further_contexts": (estimates.get(item.get("id")) or {}).get("further_contexts"),
                "contexts_ref": (estimates.get(item.get("id")) or {}).get("contexts_ref"),
                # A finding from a file read only in part says so here, so an
                # export never implies a whole reading it did not do.
                "input_truncated": True if item.get("input_truncated") else None,
                "provenance": {
                    "engine": "blackbox",
                    "product_version": product.get("version"),
                    "reported_by": item.get("source"),
                },
            }
        )

    evidence_out = []
    for (file, line, _risk), record in sorted(evidence.items(), key=lambda pair: (pair[0][0], str(pair[0][1]), pair[0][2])):
        evidence_out.append(
            {
                "evidence_id": "BE-" + _sha256([file, line, record.get("excerpt")])[:16],
                "file": file,
                "line": line,
                "excerpt_sha256": _text_sha256(str(record.get("excerpt") or "")),
                "excerpt": record.get("excerpt") or "",
                "uses": record.get("uses") or [],
                "risk": record.get("risk"),
                "citations": record.get("citations", 1),
            }
        )

    graph = report.get("dependency_graph") or {}
    nodes = [
        {
            "id": node.get("id"),
            "kind": node.get("kind"),
            "label": node.get("label"),
            "path": node.get("path"),
            "language": node.get("language"),
            "legacy": node.get("legacy"),
        }
        for node in _items(graph.get("nodes"))
    ]
    edges = [
        {
            "source": edge.get("source"),
            "target": edge.get("target"),
            "type": edge.get("dependency_type") or edge.get("type"),
            "confidence": edge.get("confidence"),
            # An import that matches more than one file is exported once per
            # candidate, and each of those edges says so and names them all.
            "ambiguous": bool(edge.get("ambiguous")),
            "candidates": list(edge.get("candidates") or []),
        }
        for edge in _items(graph.get("edges"))
    ]

    probability_view = report.get("probability") or {}
    table_rows = probability_view.get("occurrence_table") or []
    if mode == "self-contained":
        by_id = {row["id"]: row for row in table_rows}
        for finding, item in zip(findings, _items(report.get("findings"))):
            reference = finding.get("contexts_ref")
            finding["contexts"] = (by_id.get(reference) or {}).get("items", [])

    summary = report.get("summary") or {}
    block = report.get("provenance") or {}
    entries = list(block.get("entries") or [])
    document = {
        "schema": LEGACY_SCHEMA_ID if not entries else SCHEMA_ID,
        "schema_version": LEGACY_SCHEMA_VERSION if not entries else SCHEMA_VERSION,
        "generator": {
            "product": product.get("name") or "BLACKBOX",
            "version": product.get("version"),
        },
        "run": {
            "input": input_label,
            "exported_at": exported_at,
            "report_sha256": _sha256(
                {
                    "findings": report.get("findings"),
                    "risks": report.get("risks"),
                    "summary": summary,
                }
            ),
            "engine_commit": ((report.get("analysis") or {}).get("engine_build") or ""),
        },
        "export_mode": mode,
        "claim_vocabulary": CLAIM_VOCABULARY,
        "summary": {
            "total_files": summary.get("total_files"),
            "legacy_files": summary.get("legacy_files"),
            "findings": len(findings),
            "risks": len(report.get("risks") or []),
            "evidence": len(evidence_out),
            "graph_nodes": len(nodes),
            "graph_edges": len(edges),
        },
        "findings": findings,
        "evidence": evidence_out,
        "call_graph": {"nodes": nodes, "edges": edges},
        "risks": [
            {
                "risk_id": risk.get("id") or risk.get("risk_id"),
                "title": risk.get("title"),
                "severity": risk.get("severity"),
                "likelihood": risk.get("likelihood"),
                "confidence": risk.get("confidence"),
                "finding_ids": list(risk.get("finding_ids") or []),
            }
            for risk in report.get("risks") or []
        ],
        "provenance": {
            "engine": "blackbox",
            "product_version": product.get("version"),
            "method": "the engine's own report, restated; no analysis is performed here",
        },
    }
    if mode == "self-contained":
        document["occurrence_table"] = table_rows

    if entries:
        # The block is copied, never rebuilt: the export restates the engine's
        # provenance and does not decide what a number rests on.
        measurements = [dict(item) for item in report.get("measurements") or []]
        capability = [dict(item) for item in report.get("capability_measurements") or []]
        from blackbox import provenance

        problems = provenance.validate_measurements(block, measurements)
        problems.extend(provenance.validate_measurements(block, capability))
        if problems:
            raise ValueError(
                "the report's numbers do not all resolve to a provenance entry: "
                + "; ".join(problems[:5])
            )
        document["provenance"] = {
            "scheme": block.get("scheme"),
            "states": block.get("states"),
            "document": {
                "engine": "blackbox",
                "product_version": product.get("version"),
                "method": (
                    "the engine's own provenance block, restated; every number in "
                    "this document references it and no analysis is performed here"
                ),
            },
            "entries": entries,
        }
        document["measurements"] = measurements
        document["capability_measurements"] = capability
    return document


def validate_export(document: Mapping[str, Any]) -> list[str]:
    """Check a document against the shipped schema, and say what is wrong.

    A small validator over the subset of JSON Schema the export uses (type,
    required, enum, const, items, properties, additionalProperties). It is
    deliberately independent of the schema file's prose: the same rules are
    enforced here and declared there, and a test asserts they agree.
    """
    problems: list[str] = []
    name = str(document.get("schema") or "")
    path = SCHEMAS.get(name)
    if path is None:
        return [f"/schema: {name!r} is not a schema this exporter knows: {sorted(SCHEMAS)}"]
    schema = json.loads(path.read_text(encoding="utf-8"))
    _validate(document, schema, "", problems)
    return problems


_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "null": type(None),
}


def _validate(value: Any, schema: Mapping[str, Any], path: str, problems: list[str]) -> None:
    expected = schema.get("type")
    if expected:
        types = expected if isinstance(expected, list) else [expected]
        if not any(isinstance(value, _TYPES[t]) and not (t in ("integer", "number") and isinstance(value, bool)) for t in types):
            problems.append(f"{path or '/'}: expected {expected}, got {type(value).__name__}")
            return
    if "const" in schema and value != schema["const"]:
        problems.append(f"{path or '/'}: expected {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{path or '/'}: {value!r} is not one of {schema['enum']}")
    if isinstance(value, dict):
        for key in schema.get("required") or []:
            if key not in value:
                problems.append(f"{path or '/'}: missing required field {key!r}")
        properties = schema.get("properties") or {}
        for key, item in value.items():
            child = f"{path}/{key}"
            if key in properties:
                _validate(item, properties[key], child, problems)
            elif schema.get("additionalProperties") is False:
                problems.append(f"{child}: unexpected field")
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(value):
            _validate(item, schema["items"], f"{path}/{index}", problems)


def read_export(document: Mapping[str, Any]) -> dict[str, Any]:
    """Read an export of either version, and say which one was read.

    A v1 document carries no per-number provenance, so reading it does not invent
    an empty block and call it one: the block it returns is empty, the reader
    says so in ``schema_read_as``, and the origin object v1 did carry is kept
    under ``provenance.document`` where a reader can still find it.
    """

    from blackbox import provenance

    schema = str(document.get("schema") or "")
    if schema == SCHEMA_ID:
        block = dict(document.get("provenance") or {})
        read_as = f"{SCHEMA_ID} (read as v2: every number references the provenance block)"
        return {
            "schema_read_as": read_as,
            "document": dict(document),
            "provenance": block,
            "measurements": [dict(item) for item in document.get("measurements") or []],
        }
    if schema == LEGACY_SCHEMA_ID or not schema:
        origin = dict(document.get("provenance") or {})
        block = {
            "scheme": provenance.SCHEME,
            "states": dict(provenance.STATE_MEANINGS),
            "document": origin,
            "entries": [],
        }
        read_as = (
            f"{LEGACY_SCHEMA_ID} (read as v1: the document carries no provenance "
            "block, so no number in it states what it was measured on)"
            if schema
            else (
                "no schema version (read as v1: a document that names no schema is "
                "read as the first one, and it carries no per-number provenance)"
            )
        )
        return {
            "schema_read_as": read_as,
            "document": dict(document),
            "provenance": block,
            "measurements": [],
        }
    return {
        "schema_read_as": f"{schema} (unreadable: this exporter knows {SCHEMA_ID} and {LEGACY_SCHEMA_ID})",
        "document": dict(document),
        "provenance": {
            "scheme": provenance.SCHEME,
            "states": dict(provenance.STATE_MEANINGS),
            "document": {},
            "entries": [],
        },
        "measurements": [],
    }


def write_export(
    report: Mapping[str, Any],
    output: Path,
    *,
    input_label: str = "",
    exported_at: str = "",
    mode: str = "compact",
) -> Path:
    document = build_export(report, input_label=input_label, exported_at=exported_at, mode=mode)
    problems = validate_export(document)
    if problems:
        raise ValueError("the export does not match its schema: " + "; ".join(problems[:5]))
    with output.open("w", encoding="utf-8") as stream:
        json.dump(document, stream, indent=2, ensure_ascii=False)
    return output
