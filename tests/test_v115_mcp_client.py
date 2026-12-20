"""The MCP surface as a real client sees it.

Not my own transport test: this drives the server with the official MCP Python
SDK's client, over stdio, in a subprocess. If a real client would reject the
server, this fails.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

from blackbox.export import build_export
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def export_document() -> dict:
    return build_export(analyse_project(FIXTURE), input_label="legacy_sample")


def _run(export_path: Path) -> dict:
    """Connect with the official client and exercise the surface."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def session_body() -> dict:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "blackbox", "export", "mcp", "--export", str(export_path)],
            cwd=str(REPO),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                tools = await session.list_tools()
                summary = await session.call_tool("get_summary", {})
                findings = await session.call_tool("list_findings", {"limit": 2})
                validated = await session.call_tool("validate", {})
                rejected = None
                try:
                    await session.call_tool("delete_finding", {})
                except Exception as exc:  # noqa: BLE001 - the point is that it raises
                    rejected = str(exc)
                return {
                    "server": init.server_info.name,
                    "version": init.server_info.version,
                    "protocol": init.protocol_version,
                    "tools": [tool.name for tool in tools.tools],
                    "summary": json.loads(summary.content[0].text),
                    "findings": json.loads(findings.content[0].text),
                    "validated": json.loads(validated.content[0].text),
                    "rejected": rejected,
                }

    return asyncio.run(session_body())


@pytest.fixture(scope="module")
def client_result(tmp_path_factory, export_document) -> dict:
    pytest.importorskip("mcp", reason="the official MCP client is a test extra")
    path = tmp_path_factory.mktemp("mcp") / "export.json"
    path.write_text(json.dumps(export_document), encoding="utf-8")
    return _run(path)


def test_a_real_mcp_client_completes_the_handshake(client_result):
    assert client_result["server"] == "blackbox-export"
    assert client_result["version"] == "1.0.0"
    assert client_result["protocol"] == "2024-11-05"


def test_a_real_mcp_client_sees_the_read_tools(client_result):
    assert set(client_result["tools"]) == {
        "list_findings",
        "get_finding",
        "list_evidence",
        "get_evidence",
        "get_call_graph",
        "get_summary",
        "get_schema",
        "validate",
    }


def test_a_real_mcp_client_reads_results_through_the_tools(client_result, export_document):
    assert client_result["summary"]["summary"]["findings"] == len(export_document["findings"])
    assert client_result["findings"]["count"] == len(export_document["findings"])
    assert len(client_result["findings"]["findings"]) == 2
    assert client_result["validated"]["valid"] is True


def test_a_real_mcp_client_cannot_call_a_write_tool(client_result):
    assert client_result["rejected"], "an unknown tool must be rejected"
    assert "no such tool" in client_result["rejected"]
