from __future__ import annotations

import json
import re
from typing import Any

from blackbox.models import Dependency, FileRecord, serialise


def _node_key_for_file(path: str) -> str:
    return f"file:{path}"


def _node_key_for_target(target: str) -> str:
    return f"ext:{target}"


def _safe_mermaid_label(value: str, limit: int = 80) -> str:
    # Mermaid labels are quoted; keep them single-line and escape quotes/backslashes.
    cleaned = " ".join(str(value).replace("\\", "/").split())
    cleaned = cleaned.replace('"', "'")
    if len(cleaned) > limit:
        cleaned = cleaned[: limit - 3] + "..."
    return cleaned


def _sanitize_mermaid_id(raw: str) -> str:
    # Only used as a fallback; primary IDs are generated as N1, N2...
    return re.sub(r"[^A-Za-z0-9_]", "_", raw) or "N"


def build_dependency_graph(
    files: list[FileRecord],
    dependencies: list[Dependency],
) -> dict[str, Any]:
    """Build a deterministic dependency graph with evidence-linked edges."""
    nodes: dict[str, dict[str, Any]] = {}

    for record in sorted(files, key=lambda item: item.path.lower()):
        key = _node_key_for_file(record.path)
        nodes[key] = {
            "id": key,
            "kind": "file",
            "label": record.path,
            "path": record.path,
            "language": record.language,
            "legacy": record.legacy,
        }

    # Stable ordering for deterministic IDs.
    ordered_deps = sorted(
        dependencies,
        key=lambda item: (
            item.source.lower(),
            item.target.lower(),
            item.dependency_type.lower(),
            item.language.lower(),
            (item.evidence.line or 0),
            item.evidence.excerpt.lower(),
        ),
    )

    edges: list[dict[str, Any]] = []
    evidence_index: dict[str, dict[str, Any]] = {}

    for index, dep in enumerate(ordered_deps, start=1):
        edge_id = f"e{index:04d}"
        evidence_id = f"ev{index:04d}"
        source_key = _node_key_for_file(dep.source)
        target_key = (
            _node_key_for_file(dep.target)
            if dep.target in {record.path for record in files}
            else _node_key_for_target(dep.target)
        )

        if source_key not in nodes:
            nodes[source_key] = {
                "id": source_key,
                "kind": "file",
                "label": dep.source,
                "path": dep.source,
                "language": dep.language,
                "legacy": False,
            }

        if target_key not in nodes:
            nodes[target_key] = {
                "id": target_key,
                "kind": "external" if target_key.startswith("ext:") else "file",
                "label": dep.target,
                "path": dep.target,
                "language": None,
                "legacy": False,
            }

        evidence = serialise(dep.evidence)
        evidence_index[evidence_id] = {
            "evidence_id": evidence_id,
            "edge_id": edge_id,
            "source_file": dep.source,
            "target": dep.target,
            "dependency_type": dep.dependency_type,
            "language": dep.language,
            "confidence": dep.confidence,
            "evidence": evidence,
        }

        edges.append(
            {
                "id": edge_id,
                "source": source_key,
                "target": target_key,
                "source_file": dep.source,
                "target_name": dep.target,
                "dependency_type": dep.dependency_type,
                "language": dep.language,
                "line": dep.evidence.line,
                "confidence": dep.confidence,
                "evidence_id": evidence_id,
            }
        )

    ordered_nodes = [nodes[key] for key in sorted(nodes.keys(), key=str.lower)]
    return {
        "nodes": ordered_nodes,
        "edges": edges,
        "evidence_index": evidence_index,
        "stats": {
            "node_count": len(ordered_nodes),
            "edge_count": len(edges),
            "file_node_count": sum(1 for n in ordered_nodes if n["kind"] == "file"),
            "external_node_count": sum(
                1 for n in ordered_nodes if n["kind"] == "external"
            ),
        },
    }


def graph_to_json(graph: dict[str, Any]) -> dict[str, Any]:
    """Return a JSON-safe graph payload (without embedding evidence index twice)."""
    return {
        "stats": graph["stats"],
        "nodes": graph["nodes"],
        "edges": graph["edges"],
    }


def graph_to_mermaid(graph: dict[str, Any], max_edges: int = 500) -> str:
    """Render a deterministic Mermaid graph with safe node IDs."""
    nodes = graph["nodes"]
    edges = graph["edges"][:max_edges]

    # Stable alias map (never derived from raw file names).
    aliases: dict[str, str] = {}
    for index, node in enumerate(nodes, start=1):
        aliases[node["id"]] = f"N{index}"

    lines: list[str] = ["graph LR"]
    for node in nodes:
        alias = aliases[node["id"]]
        label = _safe_mermaid_label(node["label"])
        # Quote labels to avoid Mermaid parse issues with punctuation.
        lines.append(f'    {alias}["{label}"]')

    for edge in edges:
        source = aliases.get(edge["source"], _sanitize_mermaid_id(edge["source"]))
        target = aliases.get(edge["target"], _sanitize_mermaid_id(edge["target"]))
        edge_label = _safe_mermaid_label(edge["dependency_type"], limit=40)
        lines.append(f"    {source} -->|{edge_label}| {target}")

    if len(graph["edges"]) > max_edges:
        lines.append(
            f'    N_NOTE["Truncated: showing {max_edges} of {len(graph["edges"])} edges"]'
        )

    return "\n".join(lines) + "\n"


def build_evidence_index(graph: dict[str, Any]) -> dict[str, Any]:
    """Return the evidence index as a standalone JSON payload."""
    return {
        "schema": "blackbox.evidence_index.v1",
        "evidence_count": len(graph["evidence_index"]),
        "items": graph["evidence_index"],
    }
