"""A VB6 dependency's identity is what its sources say, and nothing else.

The adapter reads the declarations a VB6 tree carries - the project file's
references and components, a project group, a registry export, a setup script -
and the artefacts it can see, and gives each dependency one row with the source
of every field.

The tests hold the refusals as hard as the readings: no version without a source,
no vendor without a source, and no claim of installation or of a run-time call
from a project reference, which proves neither.

The adapter has not been tested on a real VB6 tree: the only tree it has been run
against is a synthetic fixture, and a synthetic fixture is not a substitute for a
real tree.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.vb6_dependencies import build_dependency_identities

VBP = (
    "Type=Exe\n"
    "Reference=*\\G{00020430-0000-0000-C000-000000000046}#2.0#0#C:\\Windows\\System32\\stdole2.tlb#OLE Automation\n"
    "Object={831FDD16-0C5C-11D2-A9FC-0000F8754DA1}#2.0#0; MSCOMCTL.OCX\n"
    "Form=Forms\\frmMain.frm\n"
)


def _rows(files: dict[str, str]) -> list[dict]:
    return build_dependency_identities(files)["dependencies"]


def _one(files: dict[str, str], identity_type: str, name: str) -> dict:
    for row in _rows(files):
        if row["identity_type"] == identity_type and row["name"].lower() == name.lower():
            return row
    raise AssertionError(f"no {identity_type} row named {name}")


def test_a_reference_carries_the_guid_version_and_path_it_states():
    row = _one({"Project1.vbp": VBP}, "com_reference", "OLE Automation")
    assert row["guid"] == "{00020430-0000-0000-C000-000000000046}"
    assert row["version"] == "2.0"
    assert row["version_source"] == "vbp reference line"
    assert row["path"].endswith("stdole2.tlb")
    assert row["evidence"]["line"] == 2


def test_an_object_line_names_the_component_it_needs():
    row = _one({"Project1.vbp": VBP}, "com_component", "MSCOMCTL.OCX")
    assert row["guid"] == "{831FDD16-0C5C-11D2-A9FC-0000F8754DA1}"
    assert row["version"] == "2.0"


def test_no_row_claims_installation_or_a_run_time_call():
    for row in _rows({"Project1.vbp": VBP, "lib/MSCOMCTL.OCX": ""}):
        assert row["installation"] == "NOT_PROVEN"
        assert row["runtime_reachability"] == "NOT_PROVEN"


def test_a_component_absent_from_the_tree_is_not_present_and_not_guessed():
    row = _one({"Project1.vbp": VBP}, "com_reference", "OLE Automation")
    assert row["presence"] == "NOT_IN_TREE"
    # The identity is known; the artefact is not in this tree. Those are two
    # different facts and the row keeps them apart.
    assert row["resolution_status"] == "PARTIALLY_IDENTIFIED"


def test_no_version_appears_without_a_source_that_states_it():
    # The runtime sits beside the project, which is where the adapter looks.
    row = _one({"Project1.vbp": VBP, "msvbvm60.dll": ""}, "binary", "msvbvm60.dll")
    assert row["version"] == ""
    assert row["version_source"] == ""
    assert row["resolution_status"] == "IDENTIFIED"  # for a file, the name is the identity


def test_no_vendor_appears_without_a_source_that_states_it():
    for row in _rows({"Project1.vbp": VBP, "lib/MSCOMCTL.OCX": ""}):
        assert row["vendor"] == ""
        assert row["vendor_source"] == ""


def test_one_prog_id_is_one_row_and_keeps_the_guid_it_can_prove():
    reg = (
        "[HKEY_CLASSES_ROOT\\MSComctlLib.TreeView]\n"
        '@="MSComctlLib.TreeView"\n\n'
        "[HKEY_CLASSES_ROOT\\MSComctlLib.TreeView\\CLSID]\n"
        '@="{BDD1F04B-858B-11D1-B16A-00C0F0283628}"\n'
    )
    rows = [
        row
        for row in _rows({"Project1.vbp": VBP, "com.reg": reg})
        if row["identity_type"] == "registry_prog_id"
    ]
    assert len(rows) == 1
    assert rows[0]["guid"] == "{BDD1F04B-858B-11D1-B16A-00C0F0283628}"
    assert rows[0]["prog_id"] == "MSComctlLib.TreeView"


def test_a_project_group_lists_its_projects():
    row = _one({"Group1.vbg": "Project=Project1.vbp\n", "Project1.vbp": VBP}, "project", "Project1.vbp")
    assert row["presence"] == "PRESENT_IN_TREE"
    assert row["resolution_status"] == "IDENTIFIED"


def test_a_setup_script_names_the_files_it_installs():
    iss = 'Source: "MSCOMCTL.OCX"; DestDir: "{sys}"\nSource: "msvbvm60.dll"; DestDir: "{sys}"\n'
    rows = [
        row
        for row in _rows({"Project1.vbp": VBP, "setup.iss": iss})
        if row["identity_type"] == "setup_payload"
    ]
    assert [row["name"] for row in rows] == ["MSCOMCTL.OCX", "msvbvm60.dll"]
    assert all(row["presence"] == "NOT_IN_TREE" for row in rows)


def test_a_fully_identified_component_that_is_present_is_identified():
    row = _one({"Project1.vbp": VBP, "lib/MSCOMCTL.OCX": ""}, "com_component", "MSCOMCTL.OCX")
    assert row["presence"] == "PRESENT_IN_TREE"
    assert row["resolution_status"] == "IDENTIFIED"


def test_the_same_tree_gives_the_same_rows_twice():
    files = {"Project1.vbp": VBP, "com.reg": "[HKEY_CLASSES_ROOT\\X.Y]\n", "lib/MSCOMCTL.OCX": ""}
    assert _rows(files) == _rows(files)


def test_the_synthetic_vb6_fixture_produces_rows_without_inventing_a_version():
    fixture = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"
    files = {
        str(path.relative_to(fixture)): path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(fixture.rglob("*"))
        if path.is_file()
    }
    result = build_dependency_identities(files)
    assert result["stats"]["row_count"] > 0
    for row in result["dependencies"]:
        assert row["version"] == "" or row["version_source"]
        assert row["vendor"] == "" or row["vendor_source"]
        assert row["installation"] == "NOT_PROVEN"
        assert row["runtime_reachability"] == "NOT_PROVEN"


def test_a_tree_with_no_vb6_project_has_no_vb6_dependencies():
    result = build_dependency_identities({"cli-32.exe": "", "lib/tool.dll": ""})
    assert result["stats"]["row_count"] == 0
    assert result["dependencies"] == []


def test_a_component_beside_the_project_is_read_and_one_elsewhere_is_not():
    files = {
        "proj/Project1.vbp": VBP,
        "proj/MSCOMCTL.OCX": "",
        "elsewhere/unrelated.dll": "",
    }
    rows = _rows(files)
    assert [row["name"] for row in rows if row["identity_type"] == "binary"] == ["MSCOMCTL.OCX"]


def _section(html: str) -> str:
    body = html[html.index("<h2>VB6 dependencies</h2>") :]
    return body[: body.index("</section>")]


def test_the_report_carries_the_rows_and_says_what_is_not_proven(tmp_path: Path):
    from blackbox.reports import write_html
    from blackbox.scanner import analyse_project

    fixture = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"
    report = analyse_project(fixture)
    assert report["vb6_dependencies"]["stats"]["row_count"] == 1
    out = tmp_path / "report.html"
    write_html(report, out)
    section = _section(out.read_text(encoding="utf-8"))
    assert "OLE Automation" in section
    assert "NOT_PROVEN" in section
    assert "NOT_IN_TREE" in section
    assert "vbp reference line" in section


def test_a_tree_without_a_vb6_project_says_so_instead_of_showing_a_table(tmp_path: Path):
    from blackbox.reports import write_html
    from blackbox.scanner import analyse_project

    (tmp_path / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    report = analyse_project(tmp_path)
    assert report["vb6_dependencies"]["stats"]["row_count"] == 0
    out = tmp_path / "report.html"
    write_html(report, out)
    section = _section(out.read_text(encoding="utf-8"))
    assert "No VB6 project is in this tree" in section
    assert "<table>" not in section
