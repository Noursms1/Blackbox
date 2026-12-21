"""Code outranks documentation, whatever the scores say.

A finding in a README is real and is still reported. What it cannot do is take
the top of the list from the source beside it: a file that cannot run was never
reachable, so its score cannot be read as reachability. The rule is held twice -
the exposure of a non-executable file is the floor, and the ranking puts code
ahead of non-code before it compares scores - so no combination of severity and
confidence lets a document lead.
"""

from __future__ import annotations

import pytest

from blackbox.models import FileRecord
from blackbox.priorities import rank_all_findings
from blackbox.scanner import analyse_project
from blackbox.scoring import exposure_for, has_executable_content, priority_score

SECRET = 'sk_live_9f3a1b7c2d8e4f6a5b4c3d2e'


def _record(path: str, language: str, category: str) -> FileRecord:
    return FileRecord(
        path=path,
        extension="." + path.rsplit(".", 1)[-1],
        language=language,
        category=category,
        size_bytes=1,
        legacy=False,
        binary=False,
        maturity="heuristic",
        sha256="0" * 64,
    )


# --- the exposure axis -------------------------------------------------------


def test_a_file_that_cannot_run_scores_the_floor():
    assert exposure_for("Markdown", "documentation") == 1
    assert exposure_for("JSON", "configuration") == 1
    assert exposure_for("HTML", "ui-definition") == 1
    assert exposure_for("Delphi Form", "ui-definition") == 1


def test_real_source_keeps_the_score_it_had():
    # Pinned so a future change to the axis has to say so out loud.
    assert exposure_for("Python", "source") == 2
    assert exposure_for("Delphi / Object Pascal", "source") == 2
    assert exposure_for("Classic ASP", "source") == 3
    assert exposure_for("Windows Batch", "script") == 1


def test_a_vb6_form_carries_code_and_keeps_its_exposure():
    # A .frm is filed as a form definition and its event handlers are VB6 that
    # runs, so the language decides. Dropping it would have moved a VB6 finding
    # down the list for no reason.
    assert has_executable_content("Visual Basic 6 Form", "ui-definition") is True
    assert exposure_for("Visual Basic 6 Form", "ui-definition") == 2


def test_the_score_formula_is_unchanged():
    assert priority_score(5, 2, 1, 0.75) == 7.5


# --- the ordering ------------------------------------------------------------


def test_a_document_cannot_outrank_code_even_with_the_higher_score():
    """The tier leads the sort, so a bigger number does not win.

    Severity and confidence are not comparable across the two: the README's
    score is invented here to be far larger, and the code still comes first.
    """

    findings = [
        {"id": "F-1", "title": "Hardcoded credential in source", "file": "README.md", "line": 3, "severity": "high"},
        {"id": "F-2", "title": "Hardcoded credential in source", "file": "app.py", "line": 1, "severity": "high"},
    ]
    probability = {
        "items": [
            {"finding_id": "F-1", "proposed_score": 99.0, "probability": 1.0, "claim": "structure"},
            {"finding_id": "F-2", "proposed_score": 1.0, "probability": 0.1, "claim": "structure"},
        ]
    }
    files = [
        _record("README.md", "Markdown", "documentation"),
        _record("app.py", "Python", "source"),
    ]

    ranked = rank_all_findings(
        findings=findings, probability_view=probability, risks=[], files=files
    )

    assert [item["file"] for item in ranked["items"]] == ["app.py", "README.md"]
    assert [item["file"] for item in ranked["files"]] == ["app.py", "README.md"]
    assert ranked["items"][1]["score"] == 99.0, "the score is kept, the order is not"


def test_without_file_records_nothing_is_reordered():
    """A caller that passes no records keeps the old order exactly."""

    findings = [
        {"id": "F-1", "title": "t", "file": "README.md", "line": 3, "severity": "high"},
        {"id": "F-2", "title": "t", "file": "app.py", "line": 1, "severity": "high"},
    ]
    probability = {
        "items": [
            {"finding_id": "F-1", "proposed_score": 9.0},
            {"finding_id": "F-2", "proposed_score": 1.0},
        ]
    }
    ranked = rank_all_findings(findings=findings, probability_view=probability, risks=[])
    assert [item["file"] for item in ranked["items"]] == ["README.md", "app.py"]


# --- on a real tree ----------------------------------------------------------


@pytest.fixture(scope="module")
def project(tmp_path_factory) -> dict:
    root = tmp_path_factory.mktemp("mixed") / "project"
    root.mkdir(parents=True)
    (root / "README.md").write_text(
        "# Demo\n\nSet api_key = \"%s\" before running.\n" % SECRET, encoding="utf-8"
    )
    (root / "app.py").write_text(
        'API_KEY = "%s"\n\n\ndef main():\n    return API_KEY\n' % SECRET,
        encoding="utf-8",
    )
    return analyse_project(root)


def test_a_readme_in_the_tree_never_ranks_above_a_python_file_with_findings(project):
    items = project["priorities"]["items"]
    readme = [item for item in items if item["file"].endswith("README.md")]
    code = [item for item in items if item["file"].endswith(".py")]
    assert readme, "the README must still be reported"
    assert code, "the Python file must be reported"
    assert min(item["rank"] for item in code) < min(item["rank"] for item in readme)
    assert all(item["rank"] > min(i["rank"] for i in code) for item in readme)


def test_the_readme_keeps_its_finding_and_loses_the_top_slot(project):
    files = project["priorities"]["files"]
    assert files[0]["file"] == "app.py"
    assert "README.md" in [item["file"] for item in files]
    readme = next(item for item in files if item["file"] == "README.md")
    assert readme["score"] < files[0]["score"]


def test_the_python_file_keeps_the_lead_it_had(project):
    """The code stays above the document, and the ratio is the exposure ratio.

    Both numbers moved together when the statement joiner started reading every
    language (the risk's confidence is read from the estimate, which now reads
    the statement); the ordering and the ratio between them did not move, which
    is the property this test exists for.
    """

    files = {item["file"]: item for item in project["priorities"]["files"]}
    assert files["app.py"]["score"] == 8.0
    assert files["README.md"]["score"] == 4.0
    assert files["app.py"]["score"] == 2 * files["README.md"]["score"]
