"""Environment variables, registry settings and configuration files.

The family reports a fact about where a value comes from, never that the value is
wrong. Its second half is the rule this repository keeps relearning: a connection
string that names a configuration file is evidence only when that file is in the
tree, and the reference that is not is recorded as not checked rather than
reported as though it had been read.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.families import connection_string_references, environment_reads
from blackbox.scanner import analyse_project

VB6 = "Visual Basic 6 Module"


def _claims(findings: list[dict]) -> list[str]:
    return [str(item["claim"]) for item in findings]


def test_an_environment_read_names_the_variable_it_asks_for():
    findings = environment_reads("page.asp", "Classic ASP", 'path = Environ("PATH")\n')
    assert _claims(findings) == [
        "the program reads the process environment at this line and asks for PATH"
    ]
    assert findings[0]["trace"][0]["role"] == "read"
    assert findings[0]["severity"] == "low"


def test_a_computed_variable_name_is_not_guessed():
    findings = environment_reads("page.asp", "Classic ASP", "v = Environ(name)\n")
    assert _claims(findings) == [
        "the program reads the process environment at this line, under a name it computes"
    ]
    assert findings[0]["variable"] is None


def test_a_registry_setting_carries_its_location():
    findings = environment_reads("mod.bas", VB6, 'x = GetSetting("App", "Sec", "Key")\n')
    assert _claims(findings) == [
        "the program reads a registry setting at this line: App\\Sec\\Key"
    ]


def test_python_reads_are_recognised_in_their_own_forms():
    text = 'import os\nhome = os.environ.get("HOME")\nother = os.getenv("LANG")\ncomputed = os.environ[key]\n'
    claims = _claims(environment_reads("app.py", "Python", text))
    assert claims == [
        "the program reads the process environment at this line and asks for HOME",
        "the program reads the process environment at this line and asks for LANG",
        "the program reads the process environment at this line, under a name it computes",
    ]


def test_a_comment_is_not_a_read():
    assert environment_reads("page.asp", "Classic ASP", "' Environ(\"PATH\")\n") == []


def test_a_vb6_environ_read_is_left_to_the_compatibility_layer():
    # One line must not become two findings: the compatibility rule
    # "Environment variable read (Environ$)" already reports this construct.
    assert environment_reads("mod.bas", VB6, 'path = Environ("PATH")\n') == []


def test_a_language_the_rules_are_not_written_for_reports_nothing():
    assert environment_reads("notes.md", "Markdown", 'Environ("PATH")\n') == []


def test_a_connection_string_is_reported_only_with_its_file_in_the_tree():
    line = 'Conn.ConnectionString = "File Name=cfg\\app.udl"\n'
    found, missed = connection_string_references("mod.bas", VB6, line, {"cfg/app.udl"})

    assert missed == []
    assert len(found) == 1
    roles = {item["role"]: item["file"] for item in found[0]["trace"]}
    assert roles == {"reference": "mod.bas", "sample": "cfg/app.udl"}
    assert "which is in the tree" in found[0]["claim"]


def test_a_reference_without_its_file_is_counted_as_not_checked():
    line = 'Conn.ConnectionString = "Data Source=missing.ini"\n'
    found, missed = connection_string_references("mod.bas", VB6, line, set())

    assert found == []
    assert [item["reference"] for item in missed] == ["missing.ini"]
    assert "not in the tree" in missed[0]["reason"]


def test_the_report_carries_the_family_and_the_unchecked_reference(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "mod.bas").write_text(
        'Attribute VB_Name = "mod"\n'
        "Sub Main()\n"
        '    key = GetSetting("App", "Sec", "Key")\n'
        '    Conn.ConnectionString = "File Name=cfg\\app.udl"\n'
        '    Other.ConnectionString = "Data Source=missing.ini"\n'
        "End Sub\n",
        encoding="utf-8",
    )
    (project / "mod_env.bas").write_text(
        'Attribute VB_Name = "mod_env"\n'
        "Sub Init()\n"
        '    token = Environ("API_TOKEN")\n'
        "End Sub\n",
        encoding="utf-8",
    )

    report = analyse_project(project)

    titles = [str(item.get("title")) for item in report["risks"]]
    # The registry read is a finding of this family, and the register carries it
    # under the finding's own title.
    assert "Setting read from the registry" in titles
    # The VB6 Environ read keeps the compatibility rule's aggregate, and does not
    # also arrive as a second finding from this family.
    assert "Configuration read from the process environment" in titles
    assert titles.count("Configuration read from the process environment") == 1

    references = [str(item.get("reference")) for item in report["references_not_checked"]]
    assert "missing.ini" in references and "cfg/app.udl" in references
    # Neither reference became a finding: neither file is in the tree.
    assert not any(
        "connection" in str(item.get("title", "")).lower() for item in report["risks"]
    )
