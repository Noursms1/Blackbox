"""A read-only MCP surface over an exported report.

It exposes the analysis and its evidence to a client and nothing else: every
tool reads, none writes, and the module never runs a command or an external
tool. The file it serves is opened read-only, so the worst a client can do is
read it.

The transport is JSON-RPC 2.0 over stdin/stdout, one message per line, which is
what MCP's stdio transport uses.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "blackbox-export"
SERVER_VERSION = "1.0.0"


def _read_only(value: Mapping[str, Any]) -> str:
    """Every tool in this server reads. Nothing here opens a file for writing."""
    return json.dumps(value, ensure_ascii=False, default=str)


class ExportServer:
    """Tools over one export document, loaded once, never modified."""

    def __init__(self, document: Mapping[str, Any]) -> None:
        self.document = document
        self.tools: dict[str, Callable[[dict[str, Any]], str]] = {
            "list_findings": self.list_findings,
            "get_finding": self.get_finding,
            "list_evidence": self.list_evidence,
            "get_evidence": self.get_evidence,
            "get_call_graph": self.get_call_graph,
            "get_summary": self.get_summary,
            "get_schema": self.get_schema,
            "validate": self.validate,
        }

    # ---- read tools
    def list_findings(self, arguments: dict[str, Any]) -> str:
        findings = self.document.get("findings") or []
        severity = arguments.get("severity")
        file = arguments.get("file")
        if severity:
            findings = [item for item in findings if item.get("severity") == severity]
        if file:
            findings = [item for item in findings if item.get("file") == file]
        limit = int(arguments.get("limit") or 100)
        return _read_only({"count": len(findings), "findings": findings[:limit]})

    def get_finding(self, arguments: dict[str, Any]) -> str:
        identifier = arguments.get("finding_id")
        for item in self.document.get("findings") or []:
            if item.get("finding_id") == identifier or item.get("engine_id") == identifier:
                return _read_only({"finding": item})
        return _read_only({"error": f"no finding {identifier!r}"})

    def list_evidence(self, arguments: dict[str, Any]) -> str:
        items = self.document.get("evidence") or []
        limit = int(arguments.get("limit") or 100)
        return _read_only({"count": len(items), "evidence": items[:limit]})

    def get_evidence(self, arguments: dict[str, Any]) -> str:
        identifier = arguments.get("evidence_id")
        for item in self.document.get("evidence") or []:
            if item.get("evidence_id") == identifier:
                return _read_only({"evidence": item})
        return _read_only({"error": f"no evidence {identifier!r}"})

    def get_call_graph(self, arguments: dict[str, Any]) -> str:
        graph = self.document.get("call_graph") or {}
        limit = int(arguments.get("limit") or 500)
        return _read_only(
            {
                "nodes": (graph.get("nodes") or [])[:limit],
                "edges": (graph.get("edges") or [])[:limit],
                "node_count": len(graph.get("nodes") or []),
                "edge_count": len(graph.get("edges") or []),
            }
        )

    def get_summary(self, arguments: dict[str, Any]) -> str:
        return _read_only(
            {
                "summary": self.document.get("summary") or {},
                "schema": self.document.get("schema"),
                "schema_version": self.document.get("schema_version"),
                "run": self.document.get("run") or {},
                "claim_vocabulary": self.document.get("claim_vocabulary") or {},
            }
        )

    def get_schema(self, arguments: dict[str, Any]) -> str:
        from blackbox.export import SCHEMA_PATH, SCHEMAS

        # The schema this document was written under, not the newest one: a v1
        # export served under v2's schema would describe fields it does not have.
        path = SCHEMAS.get(str(self.document.get("schema") or ""), SCHEMA_PATH)

        return _read_only({"schema": json.loads(path.read_text(encoding="utf-8"))})

    def validate(self, arguments: dict[str, Any]) -> str:
        from blackbox.export import validate_export

        problems = validate_export(self.document)
        return _read_only({"valid": not problems, "problems": problems})

    # ---- protocol
    def descriptor(self) -> list[dict[str, Any]]:
        schemas = {
            "list_findings": {"severity": {"type": "string"}, "file": {"type": "string"}, "limit": {"type": "integer"}},
            "get_finding": {"finding_id": {"type": "string"}},
            "list_evidence": {"limit": {"type": "integer"}},
            "get_evidence": {"evidence_id": {"type": "string"}},
            "get_call_graph": {"limit": {"type": "integer"}},
            "get_summary": {},
            "get_schema": {},
            "validate": {},
        }
        return [
            {
                "name": name,
                "description": f"Read-only: {name.replace('_', ' ')} from the exported report.",
                "inputSchema": {"type": "object", "properties": schemas[name], "additionalProperties": False},
            }
            for name in self.tools
        ]

    def handle(self, message: Mapping[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        identifier = message.get("id")
        params = message.get("params") or {}

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": identifier,
                "result": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            }
        if method in ("notifications/initialized", "initialized"):
            return None
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": identifier, "result": {"tools": self.descriptor()}}
        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            tool = self.tools.get(name)
            if tool is None:
                return {
                    "jsonrpc": "2.0",
                    "id": identifier,
                    "error": {"code": -32601, "message": f"no such tool: {name}"},
                }
            return {
                "jsonrpc": "2.0",
                "id": identifier,
                "result": {"content": [{"type": "text", "text": tool(arguments)}], "isError": False},
            }
        if method in ("resources/list", "prompts/list"):
            empty = "resources" if method.startswith("resources") else "prompts"
            return {"jsonrpc": "2.0", "id": identifier, "result": {empty: []}}
        return {
            "jsonrpc": "2.0",
            "id": identifier,
            "error": {"code": -32601, "message": f"unsupported method: {method}"},
        }


def serve(export_path: Path, stdin=None, stdout=None) -> None:
    """Read JSON-RPC messages line by line and answer them."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    document = json.loads(export_path.read_text(encoding="utf-8"))
    server = ExportServer(document)
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = server.handle(message)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
