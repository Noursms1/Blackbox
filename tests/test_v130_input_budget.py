"""A finding never implies a reading it did not do.

A file larger than the input budget is read up to the budget, and every finding
that names it carries `input_truncated`. This is the same defect class as the
statement-joining bug: the report saying it read something it only partly read.

The tests below hold both halves: the flag is there when the read was partial,
and it is absent when it was not, so the flag keeps meaning something.
"""

from __future__ import annotations

from pathlib import Path

from blackbox import reader
from blackbox.reader import MAX_TEXT_FILE_SIZE, read_text, read_text_budgeted
from blackbox.scanner import analyse_project

FIRST = 'DB_PASSWORD = "NOT-A-REAL-PASSWORD"'
TAIL = 'SECOND_DB_PASSWORD = "NOT-A-REAL-PASSWORD-SECOND"'
FILLER = "# a line of filler so the file is longer than the budget\n"


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "proj"
    project.mkdir()
    body = [FIRST, FILLER * 20, TAIL, FILLER * 20]
    (project / "app.py").write_text("\n".join(body), encoding="utf-8")
    (project / "small.py").write_text('OTHER_DB_PASSWORD = "NOT-A-REAL-PASSWORD"\n', encoding="utf-8")
    return project


def _flagged(report: dict) -> list[dict]:
    """Every node in the report that carries the truncation flag."""
    found: list[dict] = []

    def walk(value: object) -> None:
        if isinstance(value, dict):
            if value.get("input_truncated"):
                found.append(value)
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(report)
    return found


def test_a_truncated_file_is_reported_with_how_much_was_read(tmp_path: Path):
    project = _project(tmp_path)
    budget = 300
    report = analyse_project(project, input_budget=budget)

    rows = report["truncated_files"]
    assert [row["path"] for row in rows] == ["app.py"]
    row = rows[0]
    assert row["budget"] == budget
    assert row["bytes_total"] > row["bytes_read"] > 0
    assert row["bytes_read"] <= budget
    assert report["coverage"]["truncated"] == 1
    assert report["summary"]["truncated_files"] == 1


def test_every_finding_from_a_truncated_file_carries_the_flag(tmp_path: Path):
    project = _project(tmp_path)
    report = analyse_project(project, input_budget=300)

    flagged = _flagged(report)
    assert flagged, "no finding carries the flag; the test would prove nothing"
    assert {item["file"] for item in flagged} == {"app.py"}

    # The rule the flag exists for: nothing may name app.py without it.
    def walk(value: object) -> None:
        if isinstance(value, dict):
            if value.get("file") == "app.py" and value.get("line"):
                assert value.get("input_truncated") is True, value
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(report)


def test_a_finding_from_a_whole_file_carries_no_flag(tmp_path: Path):
    project = _project(tmp_path)
    report = analyse_project(project, input_budget=300)
    assert report["truncated_files"]
    assert not any(
        item.get("file") == "small.py" and item.get("input_truncated")
        for item in _flagged(report)
    )


def _cited_lines(report: dict, name: str = "app.py") -> set[int]:
    """The lines of `name` the report cites anywhere."""

    found: set[int] = set()

    def walk(value: object) -> None:
        if isinstance(value, dict):
            if value.get("file") == name and isinstance(value.get("line"), int):
                found.add(int(value["line"]))
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(report)
    return found


def test_the_budget_stops_the_read_so_the_tail_is_not_analysed(tmp_path: Path):
    project = _project(tmp_path)
    partial = analyse_project(project, input_budget=300)
    whole = analyse_project(project)

    # The value itself is redacted from every section, so the evidence that the
    # tail was read is the line it sits on. The tail is line 23; a 300-byte
    # budget cannot reach it.
    tail_line = 23
    assert tail_line in _cited_lines(whole)
    assert tail_line not in _cited_lines(partial)
    assert max(_cited_lines(whole)) > max(_cited_lines(partial))
    assert not whole["truncated_files"]


def test_the_cut_falls_on_a_line_boundary_and_never_inside_one(tmp_path: Path):
    path = tmp_path / "lines.txt"
    path.write_text("".join(f"line {index:03d}\n" for index in range(100)), encoding="utf-8")

    result = read_text_budgeted(path, 95)

    assert result.truncated is True
    assert result.error is None
    assert result.text.endswith("\n")
    assert result.bytes_read <= 95
    # 95 bytes is ten whole lines of nine; the cut never lands mid-line.
    assert result.text == "".join(f"line {index:03d}\n" for index in range(10))
    assert result.bytes_total == path.stat().st_size


def test_a_file_within_the_budget_is_whole_and_unflagged(tmp_path: Path):
    path = tmp_path / "lines.txt"
    path.write_text("one\ntwo\n", encoding="utf-8")

    result = read_text_budgeted(path, 1024)

    assert result.truncated is False
    assert result.bytes_read == result.bytes_total
    assert result.text == "one\ntwo\n"


def test_read_text_still_refuses_what_it_cannot_read_whole(tmp_path: Path, monkeypatch):
    path = tmp_path / "lines.txt"
    path.write_text("one\ntwo\nthree\n", encoding="utf-8")
    monkeypatch.setattr(reader, "MAX_TEXT_FILE_SIZE", 6)

    text, error = read_text(path)

    assert text == ""
    assert error == "File exceeds the 10 MB text-analysis limit."


def test_the_default_budget_is_the_one_documented():
    assert MAX_TEXT_FILE_SIZE == 10 * 1024 * 1024
