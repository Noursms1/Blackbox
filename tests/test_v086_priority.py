from __future__ import annotations

from pathlib import Path

from blackbox.reports import write_html
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_sample"


def test_priority_list_is_ranked_and_deterministic():
    first = analyse_project(FIXTURE)
    second = analyse_project(FIXTURE)

    items = first["priorities"]["items"]
    assert items
    assert [item["score"] for item in items] == sorted(
        (item["score"] for item in items), reverse=True
    )
    assert [item["rank"] for item in items] == list(range(1, len(items) + 1))
    assert first["priorities"] == second["priorities"]
    assert first["summary"]["priority_items"] == len(items)


def test_priority_scores_use_the_ledger_formula():
    report = analyse_project(FIXTURE)

    # The report's priority list is the unified order; the formula view is kept
    # beside it so the arithmetic can still be checked line by line.
    for item in report["priorities_by_score"]["items"]:
        expected = round(
            item["severity_value"]
            * item["exposure"]
            * item["centrality"]
            * item["confidence"],
            2,
        )
        assert item["score"] == expected
        assert item["reason_code"]


def test_file_ranking_aggregates_findings():
    report = analyse_project(FIXTURE)
    files = report["priorities"]["files"]

    assert files
    assert files[0]["file"] == "Main.frm"
    # The score is the proposed score of the worst finding in the file, in the
    # same order the findings table and the risk register use.
    top = report["priorities"]["items"][0]
    assert files[0]["score"] == top["score"]
    assert files[0]["findings"] >= 1
    assert report["summary"]["top_priority_file"] == files[0]["file"]
    assert [item["rank"] for item in files] == list(range(1, len(files) + 1))
    assert [item["score"] for item in files] == sorted(
        (item["score"] for item in files), reverse=True
    )


def test_priority_section_is_in_the_report(tmp_path: Path):
    report = analyse_project(FIXTURE)
    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")

    assert "Priority list" in html
    assert "severity x exposure x centrality x the probability of" in html
    assert "Main.frm" in html


def test_priority_list_is_empty_without_compatibility_findings(tmp_path: Path):
    project = tmp_path / "clean"
    project.mkdir()
    (project / "notes.txt").write_text("nothing to see\n", encoding="utf-8")

    report = analyse_project(project)
    assert report["priorities"]["items"] == []
    assert report["summary"]["priority_items"] == 0
    assert report["summary"]["top_priority_file"] is None

    out = tmp_path / "report.html"
    write_html(report, out)
    html = out.read_text(encoding="utf-8")
    assert "No finding to rank." in html
    assert "No file to rank." in html
