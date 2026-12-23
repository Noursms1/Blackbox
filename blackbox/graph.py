from __future__ import annotations

import json
import re
import sys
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


MODULE_SUFFIXES = (".py", ".rb")
STDLIB_MODULES = frozenset(getattr(sys, "stdlib_module_names", ()))
PACKAGE_INITIALISERS = ("__init__.py",)


def _module_index(files: list[FileRecord]) -> dict[tuple[str, ...], list[str]]:
    """Every way a module name can be written, mapped to the files that carry it.

    A module name is a path with dots instead of separators: `a.b.c` is `a/b/c.py`
    or the package `a/b/c/`. The tree's root is not known - a checkout may sit
    under any directory - so each file registers every suffix of its path, and a
    name is placed only when exactly one file answers to it.
    """

    index: dict[tuple[str, ...], list[str]] = {}
    for record in files:
        path = record.path.replace("\\", "/")
        parts = path.split("/")
        name = parts[-1]
        if name in PACKAGE_INITIALISERS:
            segments = parts[:-1]
        elif name.endswith(MODULE_SUFFIXES):
            segments = parts[:-1] + [name.rsplit(".", 1)[0]]
        else:
            continue
        if not segments:
            continue
        for start in range(len(segments)):
            index.setdefault(tuple(segments[start:]), []).append(path)
    return index


def _resolve_module(
    target: str, index: dict[tuple[str, ...], list[str]]
) -> tuple[list[str], str]:
    """Every file a module name could name, and which of three states it is in.

    `placed` is one file and one only. `ambiguous` is more than one, which happens
    when a tree carries two copies of a package: every candidate is returned, in
    path order, so the caller can report each of them rather than pick one, which
    would be a guess. `unplaced` is no file at all, which is what a
    standard-library or third-party module looks like from inside a tree.
    """

    segments = tuple(part for part in target.split(".") if part)
    if not segments:
        return [], "unplaced"
    candidates = sorted(set(index.get(segments, [])))
    if len(candidates) == 1:
        return candidates, "placed"
    if len(candidates) > 1:
        return candidates, "ambiguous"
    return [], "unplaced"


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
    known_paths = {record.path for record in files}
    module_index = _module_index(files)
    module_states = {"placed": 0, "ambiguous": 0, "unplaced": 0}
    stdlib_unplaced = 0
    ambiguous_edges = 0

    for index, dep in enumerate(ordered_deps, start=1):
        evidence_id = f"ev{index:04d}"
        source_key = _node_key_for_file(dep.source)
        if dep.target in known_paths:
            candidates, state = [dep.target], "placed"
        else:
            candidates, state = _resolve_module(dep.target, module_index)
            module_states[state] += 1
            if state == "unplaced":
                head = dep.target.split(".")[0]
                if dep.language == "Python" and head in STDLIB_MODULES:
                    stdlib_unplaced += 1
        # A name that matches more than one file is one import statement and one
        # edge per candidate. The graph names every file the name could mean and
        # marks each edge ambiguous; choosing one of them would be an invention.
        ambiguous = state == "ambiguous"
        resolved = candidates if candidates else [None]
        edge_ids: list[str] = []

        if source_key not in nodes:
            nodes[source_key] = {
                "id": source_key,
                "kind": "file",
                "label": dep.source,
                "path": dep.source,
                "language": dep.language,
                "legacy": False,
            }

        for candidate in resolved:
            edge_id = f"e{len(edges) + 1:04d}"
            edge_ids.append(edge_id)
            target_key = (
                _node_key_for_file(candidate)
                if candidate
                else _node_key_for_target(dep.target)
            )

            if target_key not in nodes:
                nodes[target_key] = {
                    "id": target_key,
                    "kind": "external" if target_key.startswith("ext:") else "file",
                    "label": candidate or dep.target,
                    "path": candidate or dep.target,
                    "language": None,
                    "legacy": False,
                }

            if ambiguous:
                ambiguous_edges += 1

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
                    "ambiguous": ambiguous,
                    "candidates": list(candidates),
                }
            )

        # One evidence record per import statement, naming every edge it supports:
        # an ambiguous statement is one reading of the code, not two.
        evidence_index[evidence_id] = {
            "evidence_id": evidence_id,
            "edge_id": edge_ids[0],
            "edge_ids": edge_ids,
            "source_file": dep.source,
            "target": dep.target,
            "dependency_type": dep.dependency_type,
            "language": dep.language,
            "confidence": dep.confidence,
            "evidence": serialise(dep.evidence),
        }

    ordered_nodes = [nodes[key] for key in sorted(nodes.keys(), key=str.lower)]
    return {
        "nodes": ordered_nodes,
        "edges": edges,
        "evidence_index": evidence_index,
        "stats": {
            "node_count": len(ordered_nodes),
            # `edge_count` counts edges, and an ambiguous import contributes one
            # edge per candidate; `import_count` counts the statements they come
            # from. Both are stated so neither can be read as the other.
            "edge_count": len(edges),
            "import_count": len(ordered_deps),
            "ambiguous_edges": ambiguous_edges,
            "file_node_count": sum(1 for n in ordered_nodes if n["kind"] == "file"),
            "external_node_count": sum(
                1 for n in ordered_nodes if n["kind"] == "external"
            ),
            "modules_placed": module_states["placed"],
            "modules_ambiguous": module_states["ambiguous"],
            "modules_unplaced": module_states["unplaced"],
            "modules_unplaced_standard_library": stdlib_unplaced,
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
        edge_label = _safe_mermaid_label(
            edge["dependency_type"] + (" (ambiguous)" if edge.get("ambiguous") else ""),
            limit=40,
        )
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
