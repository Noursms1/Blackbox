import json
from pathlib import Path

from blackbox.adapters import default_registry
from blackbox.cli import main
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_sample"


def test_graph_edges_have_required_fields():
    report = analyse_project(FIXTURE)
    edges = report["dependency_graph"]["edges"]

    assert edges
    for edge in edges:
        assert edge["source_file"]
        assert isinstance(edge["line"], int)
        assert isinstance(edge["confidence"], float)
        assert edge["evidence_id"]


def test_evidence_index_covers_all_edges():
    report = analyse_project(FIXTURE)
    edges = report["dependency_graph"]["edges"]
    evidence_items = report["evidence_index"]["items"]

    edge_ids = {edge["evidence_id"] for edge in edges}
    assert edge_ids
    assert edge_ids.issubset(set(evidence_items.keys()))
    for evidence_id in edge_ids:
        item = evidence_items[evidence_id]
        assert item["evidence_id"] == evidence_id
        assert item["source_file"]
        assert item["evidence"]["file"]
        assert isinstance(item["evidence"]["line"], int)


def test_mermaid_is_safe_and_deterministic():
    report = analyse_project(FIXTURE)
    mermaid = report["dependency_graph_mermaid"]
    lines = mermaid.strip().splitlines()

    assert lines[0] == "graph LR"
    # Node IDs must be generated aliases (N1, N2...) not raw file paths.
    for line in lines[1:]:
        if line.strip().startswith("N") and "[" in line:
            node_id = line.strip().split("[", 1)[0]
            assert node_id.replace("_", "").isalnum()
            assert "." not in node_id
            assert "/" not in node_id
            assert "\\" not in node_id

    report2 = analyse_project(FIXTURE)
    assert mermaid == report2["dependency_graph_mermaid"]


def test_registry_resolves_generic_adapter_deterministically():
    registry_a = default_registry()
    registry_b = default_registry()

    first = registry_a.resolve("COBOL")
    second = registry_a.resolve("COBOL")
    unknown = registry_b.resolve("Some Unknown Language")

    assert first.id == "generic"
    assert second.id == "generic"
    assert unknown.id == "generic"
    # Same registry returns the same fallback instance (stable selection).
    assert first is second
    # Different registries both resolve deterministically to the generic adapter.
    assert unknown.id == registry_a.resolve("Visual Basic 6 Form").id



def test_analysis_is_deterministic_for_same_input():
    report1 = analyse_project(FIXTURE)
    report2 = analyse_project(FIXTURE)

    # Volatile fields differ by design.
    volatile = {"generated_at_utc", "host_platform"}
    a1 = dict(report1["analysis"])
    a2 = dict(report2["analysis"])
    for key in volatile:
        a1.pop(key, None)
        a2.pop(key, None)

    assert a1 == a2
    assert report1["summary"] == report2["summary"]
    assert report1["dependencies"] == report2["dependencies"]
    assert report1["dependency_graph"] == report2["dependency_graph"]
    assert report1["evidence_index"] == report2["evidence_index"]
    assert report1["dependency_graph_mermaid"] == report2["dependency_graph_mermaid"]


def test_cli_exports_graph_and_evidence_files(tmp_path: Path):
    out = tmp_path / "out"
    code = main([str(FIXTURE), "--out", str(out), "--unlabeled"])

    assert code == 0
    assert (out / "report.json").exists()
    assert (out / "report.html").exists()
    assert (out / "dependency_graph.json").exists()
    assert (out / "dependency_graph.mmd").exists()
    assert (out / "evidence_index.json").exists()
    assert (out / "files.csv").exists()
    assert (out / "dependencies.csv").exists()
    assert (out / "risks.csv").exists()

    graph = json.loads((out / "dependency_graph.json").read_text(encoding="utf-8"))
    evidence = json.loads((out / "evidence_index.json").read_text(encoding="utf-8"))
    mermaid = (out / "dependency_graph.mmd").read_text(encoding="utf-8")

    assert graph["stats"]["edge_count"] == len(graph["edges"])
    assert evidence["evidence_count"] == len(evidence["items"])
    assert mermaid.startswith("graph LR")
