"""The responsibility map reads a file's own text and says what it shows.

It is the first step toward business-rule extraction, and it carries one rule
from the capability baseline: the map is a reading of the code's shape, not a
statement about who is responsible for it. A file with no signal is `unknown`,
and every role names the line and the signal behind it.
"""

from __future__ import annotations

from pathlib import Path

from blackbox.responsibility import ROLES, map_file, map_project
from blackbox.scanner import analyse_project


def _roles(item: dict) -> list[str]:
    return [entry["role"] for entry in item["roles"]]


def test_an_entry_point_is_found_in_each_language_it_knows():
    vb6 = map_file("m.bas", "Visual Basic 6 Module", "Sub Main()\nEnd Sub\n")
    python = map_file("app.py", "Python", 'if __name__ == "__main__":\n    run()\n')
    go = map_file("cmd/main.go", "Go", "package main\n\nfunc main() {}\n")

    assert vb6["primary"] == "entry_point"
    assert python["primary"] == "entry_point"
    assert go["primary"] == "entry_point"


def test_data_access_and_configuration_are_read_from_their_own_lines():
    item = map_file(
        "m.bas",
        "Visual Basic 6 Module",
        'Sub Load()\n  rs.Open "SELECT id FROM users"\n  token = Environ("TOKEN")\nEnd Sub\n',
    )
    assert set(_roles(item)) == {"data_access", "configuration"}
    lines = {entry["role"]: entry["line"] for entry in item["roles"]}
    assert lines["data_access"] == 2
    assert lines["configuration"] == 3


def test_every_role_names_its_line_its_signal_and_its_basis():
    item = map_file("m.bas", "Visual Basic 6 Module", 'Sub Main()\n  MsgBox "hi"\nEnd Sub\n')
    assert item["roles"]
    for entry in item["roles"]:
        assert entry["role"] in ROLES
        assert isinstance(entry["line"], int) and entry["line"] > 0
        assert entry["signal"]
        assert entry["basis"] == "text"


def test_a_file_with_no_signal_is_unknown_rather_than_guessed():
    item = map_file("notes.md", "Markdown", "# Notes\n\nNothing here.\n")
    assert item["primary"] == "unknown"
    assert item["roles"] == []


def test_a_comment_line_is_not_a_signal():
    item = map_file("m.bas", "Visual Basic 6 Module", "' Sub Main()\n' Environ(\"X\")\n")
    assert item["roles"] == []
    assert item["primary"] == "unknown"


def test_the_map_carries_no_field_that_would_read_as_ownership():
    item = map_file("m.bas", "Visual Basic 6 Module", "Sub Main()\nEnd Sub\n")
    assert set(item) == {"file", "language", "primary", "roles"}


def test_the_map_is_deterministic_and_sorted_by_path():
    entries = [
        ("b.bas", "Visual Basic 6 Module", "Sub Main()\nEnd Sub\n"),
        ("a.py", "Python", "x = 1\n"),
    ]
    first = map_project(entries)
    assert [item["file"] for item in first] == ["a.py", "b.bas"]
    assert first == map_project(list(reversed(entries)))


def test_the_report_carries_one_entry_per_analysed_file(tmp_path: Path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "main.bas").write_text(
        'Attribute VB_Name = "main"\nSub Main()\n  Open "data.txt" For Input As #1\nEnd Sub\n',
        encoding="utf-8",
    )
    (project / "readme.md").write_text("# Notes\n", encoding="utf-8")

    report = analyse_project(project)
    entries = {item["file"]: item for item in report["responsibility_map"]}

    assert entries["main.bas"]["primary"] == "entry_point"
    assert "data_access" in _roles(entries["main.bas"])
    assert entries["readme.md"]["primary"] == "unknown"
