"""Phase 0: the export layer, read-only MCP and the SBOM.

Each test answers one of the seven acceptance conditions. The engine is not
touched by any of them: every test reads a report the engine produced.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pytest

from blackbox.export import build_export, validate_export, write_export
from blackbox.mcp import ExportServer, serve
from blackbox.sbom import build_sbom
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"


@pytest.fixture(scope="module")
def report() -> dict:
    return analyse_project(FIXTURE)


@pytest.fixture(scope="module")
def export(report) -> dict:
    return build_export(report, input_label="legacy_sample", exported_at="2026-12-20T00:00:00Z")


# 1. the exported JSON matches the original report
def test_the_export_matches_the_report_it_came_from(report, export):
    by_engine_id = {item.get("engine_id"): item for item in export["findings"]}
    for finding in report["findings"]:
        exported = by_engine_id[finding["id"]]
        assert exported["title"] == finding["title"]
        assert exported["file"] == finding["file"]
        assert exported["line"] == finding["line"]
        assert exported["severity"] == finding.get("severity")
    assert export["summary"]["findings"] == len(report["findings"])
    assert export["summary"]["risks"] == len(report["risks"])
    assert export["generator"]["version"] == report["product"]["version"]


# 2. no finding, evidence or context is lost
def test_nothing_is_lost_from_the_report(report, export):
    assert len(export["findings"]) == len(report["findings"])
    evidence_entries = sum(len(risk.get("evidence") or []) for risk in report["risks"])
    # One record per distinct place a risk cites, with the repetitions counted,
    # so the number of citations still adds up to what the report holds.
    assert sum(item["citations"] for item in export["evidence"]) == evidence_entries
    distinct = {
        (entry.get("file"), entry.get("line"), risk.get("title"))
        for risk in report["risks"]
        for entry in risk.get("evidence") or []
    }
    assert len(export["evidence"]) == len(distinct)
    estimates = (report.get("probability") or {}).get("items") or []
    by_engine_id = {item.get("engine_id"): item for item in export["findings"]}
    for estimate in estimates:
        exported = by_engine_id[estimate["finding_id"]]
        assert exported["context_count"] == estimate["context_count"]
        assert exported["further_contexts"] == estimate["further_contexts"]
        assert exported["contexts_ref"] == estimate.get("contexts_ref")
    assert export["summary"]["graph_nodes"] == len(report["dependency_graph"]["nodes"])
    assert export["summary"]["graph_edges"] == len(report["dependency_graph"]["edges"])


# 3. ids are stable across repeated exports of the same results
def test_ids_are_stable_across_exports_and_across_order(report, export):
    again = build_export(report)
    assert [item["finding_id"] for item in export["findings"]] == [
        item["finding_id"] for item in again["findings"]
    ]
    shuffled = dict(report)
    shuffled["findings"] = list(reversed(report["findings"]))
    reordered = build_export(shuffled)
    assert sorted(item["finding_id"] for item in reordered["findings"]) == sorted(
        item["finding_id"] for item in export["findings"]
    )


def test_two_identical_findings_stay_two_findings(report):
    doubled = dict(report)
    doubled["findings"] = list(report["findings"]) + [dict(report["findings"][0])]
    export = build_export(doubled)
    ids = [item["finding_id"] for item in export["findings"]]
    assert len(ids) == len(report["findings"]) + 1
    assert len(set(ids)) == len(ids), "the duplicate must not collapse or collide"


# 4. schema validation passes, and catches a broken document
def test_the_export_validates_against_the_shipped_schema(export):
    assert validate_export(export) == []


def test_a_broken_export_is_rejected(export):
    broken = json.loads(json.dumps(export))
    del broken["findings"][0]["finding_id"]
    problems = validate_export(broken)
    assert any("finding_id" in problem for problem in problems)
    # v2 is the version this report is exported under; v3 is not a version, and
    # a document that names one is refused rather than validated as v2.
    broken["schema"] = "blackbox.export/v3"
    problems = validate_export(broken)
    assert any("not a schema this exporter knows" in problem for problem in problems)


def test_write_export_refuses_to_write_an_invalid_document(tmp_path, export):
    broken = json.loads(json.dumps(export))
    broken["schema_version"] = None
    with pytest.raises(ValueError):
        write_export(broken, tmp_path / "out.json")


# 5. MCP reads, and can only read
WRITE_VERBS = ("write", "set_", "update", "delete", "create", "apply", "run", "exec", "post", "put")


def test_the_mcp_surface_has_no_write_tool(export):
    server = ExportServer(export)
    for name in server.tools:
        assert not any(name.startswith(verb) or f"_{verb}" in name for verb in WRITE_VERBS), name
    descriptors = server.descriptor()
    assert {item["name"] for item in descriptors} == set(server.tools)


def test_the_mcp_server_cannot_change_the_export_it_serves(tmp_path, export):
    path = tmp_path / "export.json"
    path.write_text(json.dumps(export), encoding="utf-8")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    server = ExportServer(export)
    for name, tool in server.tools.items():
        tool({})
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_the_mcp_module_never_opens_a_file_for_writing():
    source = (Path(__file__).resolve().parents[1] / "blackbox" / "mcp.py").read_text(encoding="utf-8")
    for pattern in ('"w"', "'w'", '"a"', "'a'", "write_text", "unlink", "os.remove", "subprocess"):
        assert pattern not in source, pattern


def test_the_mcp_transport_answers_initialize_list_and_call(export):
    stdin = io.StringIO(
        "\n".join(
            json.dumps(message)
            for message in (
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_summary", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "write_file", "arguments": {}}},
            )
        )
        + "\n"
    )
    stdout = io.StringIO()
    import tempfile

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump(export, handle)
        path = Path(handle.name)
    serve(path, stdin=stdin, stdout=stdout)
    replies = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert replies[0]["result"]["serverInfo"]["name"] == "blackbox-export"
    assert any(item["name"] == "get_finding" for item in replies[1]["result"]["tools"])
    assert json.loads(replies[2]["result"]["content"][0]["text"])["summary"]["findings"] == len(export["findings"])
    assert replies[3]["error"]["code"] == -32601


# 6. the SBOM matches the inventory and invents nothing
def test_the_sbom_matches_the_dependency_inventory(report):
    sbom = build_sbom(report, created_at="2026-12-20T00:00:00Z")
    inventory = report["dependencies"]
    paths = set()
    edges = 0
    for dependency in inventory:
        source = dependency.get("source") if isinstance(dependency, dict) else getattr(dependency, "source", None)
        target = dependency.get("target") if isinstance(dependency, dict) else getattr(dependency, "target", None)
        paths.update(path for path in (source, target) if path)
        edges += 1
    components = {component["name"] for component in sbom["components"]}
    assert components == paths
    depends_on = sum(len(entry["dependsOn"]) for entry in sbom["dependencies"])
    assert depends_on == edges
    assert sbom["metadata"]["properties"][2]["value"] == str(edges)
    assert sbom["metadata"]["timestamp"] == "2026-12-20T00:00:00Z"
    assert sbom["metadata"]["properties"][0]["name"] == "blackbox:data_source"


def test_the_sbom_invents_no_package_or_version(report):
    sbom = build_sbom(report, created_at="2026-12-20T00:00:00Z")
    for component in sbom["components"]:
        assert "version" not in component
        assert "licenses" not in component
        assert component["type"] == "file"


# 7. no regression: the engine's own numbers are what they were
def test_the_export_does_not_change_the_report(report):
    before = json.dumps(report, sort_keys=True, default=str)
    build_export(report)
    build_sbom(report, created_at="2026-12-20T00:00:00Z")
    ExportServer(build_export(report)).list_findings({})
    assert json.dumps(report, sort_keys=True, default=str) == before


# ---- P0: the official CycloneDX validator, offline
def test_the_sbom_passes_the_official_cyclonedx_validator(report):
    pytest.importorskip("cyclonedx", reason="the CycloneDX validator is an extra")
    from blackbox.sbom import validate_sbom

    document = build_sbom(report, created_at="2026-12-20T00:00:00Z")
    assert validate_sbom(document) == []


def test_the_cyclonedx_validator_rejects_a_broken_sbom(report):
    pytest.importorskip("cyclonedx", reason="the CycloneDX validator is an extra")
    from blackbox.sbom import validate_sbom

    document = build_sbom(report, created_at="2026-12-20T00:00:00Z")
    document["components"] = [{"type": "not-a-real-type", "bom-ref": "x", "name": "x"}]
    problems = validate_sbom(document)
    assert problems and "not-a-real-type" in problems[0]


def test_write_sbom_refuses_a_document_the_validator_rejects(tmp_path, monkeypatch, report):
    from blackbox import sbom as module

    monkeypatch.setattr(module, "build_sbom", lambda *a, **k: {"bomFormat": "CycloneDX", "specVersion": "1.5", "components": [{"type": "nonsense"}]})
    with pytest.raises(ValueError):
        module.write_sbom(report, tmp_path / "sbom.json", created_at="2026-12-20T00:00:00Z")


# ---- P0: the MCP server as a real process, over its real transport
def test_the_mcp_server_runs_as_a_process_and_answers_the_protocol(tmp_path, export):
    import subprocess
    import sys

    path = tmp_path / "export.json"
    path.write_text(json.dumps(export), encoding="utf-8")
    finding_id = export["findings"][0]["finding_id"]

    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_findings", "arguments": {"limit": 2}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_finding", "arguments": {"finding_id": finding_id}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "validate", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "delete_finding", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 7, "method": "no/such/method"},
    ]
    payload = "\n".join(json.dumps(message) for message in messages) + "\n"

    completed = subprocess.run(
        [sys.executable, "-m", "blackbox", "export", "mcp", "--export", str(path)],
        input=payload,
        capture_output=True,
        text=True,
        timeout=120,
        cwd=Path(__file__).resolve().parents[1],
    )
    assert completed.returncode == 0, completed.stderr
    replies = [json.loads(line) for line in completed.stdout.splitlines() if line.strip()]
    # One reply per request, and none for the notification.
    assert len(replies) == len(messages) - 1
    assert replies[0]["result"]["serverInfo"]["name"] == "blackbox-export"
    assert replies[0]["result"]["capabilities"]["tools"] == {"listChanged": False}
    names = {tool["name"] for tool in replies[1]["result"]["tools"]}
    assert "get_finding" in names and "validate" in names
    listed = json.loads(replies[2]["result"]["content"][0]["text"])
    assert listed["count"] == len(export["findings"]) and len(listed["findings"]) == 2
    got = json.loads(replies[3]["result"]["content"][0]["text"])
    assert got["finding"]["finding_id"] == finding_id
    assert json.loads(replies[4]["result"]["content"][0]["text"])["valid"] is True
    assert replies[5]["error"]["code"] == -32601
    assert replies[6]["error"]["code"] == -32601


def test_the_mcp_process_leaves_the_export_untouched(tmp_path, export):
    import subprocess
    import sys

    path = tmp_path / "export.json"
    path.write_text(json.dumps(export), encoding="utf-8")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_evidence", "arguments": {}}}) + "\n"
    subprocess.run(
        [sys.executable, "-m", "blackbox", "export", "mcp", "--export", str(path)],
        input=payload, capture_output=True, text=True, timeout=120,
        cwd=Path(__file__).resolve().parents[1],
    )
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


# ---- P1: the two export modes carry the same information
def test_compact_and_self_contained_export_the_same_findings(report):
    compact = build_export(report)
    full = build_export(report, mode="self-contained")
    assert compact["export_mode"] == "compact"
    assert full["export_mode"] == "self-contained"
    assert [item["finding_id"] for item in compact["findings"]] == [
        item["finding_id"] for item in full["findings"]
    ]
    assert compact["summary"] == full["summary"]


def test_the_two_modes_resolve_to_the_same_contexts(report):
    from blackbox.occurrences import contexts_for

    view = report["probability"]
    compact = build_export(report)
    full = build_export(report, mode="self-contained")
    table = {row["id"]: row for row in full["occurrence_table"]}
    for small, big in zip(compact["findings"], full["findings"]):
        reference = small.get("contexts_ref")
        from_compact = (table.get(reference) or {}).get("items", []) if reference else []
        from_full = big.get("contexts") or []
        assert from_compact == from_full, small["finding_id"]
    # And the compact document really does reference rather than embed.
    assert "occurrence_table" not in compact
    assert all("contexts" not in item for item in compact["findings"])


def test_an_unknown_mode_is_refused(report):
    with pytest.raises(ValueError):
        build_export(report, mode="verbose")
