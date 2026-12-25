"""Gate 1's last mile: the report renders the rollup, and cannot disagree with it.

`G1-007` says the report's totals match the manifest's. Until this file existed
nothing held it. The report walked the tree with a fixed directory list and
counted its own inventory; the manifest walked it with the tree's own boundary.
Two computations, close enough to look like one number, and nothing that
noticed when they drifted.

The report now reads the manifest and renders `blackbox.gate1_rollup.rollup`,
so the number it prints is the number the manifest produced. These tests hold
four things:

1. the six states the report prints are the rollup's states, on a tree where
   the old walk and the boundary disagree - an ignored file, a tracked file in
   a directory the walk skipped, a file the engine reads that the manifest's
   default parser list did not name;
2. the report follows the manifest, not the tree: flip a file's manifest state
   and the report's number moves with it, without a second count;
3. a manifest whose own arithmetic does not close fails the report instead of
   being papered over;
4. a source that is not a working tree still analyses, and says which boundary
   its inventory came from, because the rollup has no input for it.

    pytest tests/test_v161_report_reads_rollup.py -q
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

import blackbox.scanner as scanner
from blackbox.detector import analysable_extensions
from blackbox.gate1_rollup import RollupError, rollup
from blackbox.input_manifest import build_manifest
from blackbox.scanner import analyse_project


# --- git fixtures, the same shape as the input-contract and rollup fixtures ---

def git(repo: Path, *args: str) -> str:
    env = dict(os.environ)
    env.update({
        "GIT_AUTHOR_NAME": "fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
        "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
        "HOME": str(repo.parent), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
    })
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          text=True, env=env, check=True).stdout


def new_repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "fixture")
    git(repo, "config", "user.email", "fixture@example.invalid")
    return repo


def write(repo: Path, rel: str, text: str) -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def commit(repo: Path, message: str = "fixture") -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


def boundary_repo(tmp_path: Path) -> Path:
    """Five subject files, on a tree where the old walk and the boundary differ.

    - `src/app.py` and `bin/tool.py` are sources. The walk skipped `bin` by name,
      git does not: the boundary is the tree's, not a list in the code.
      `src/app.py` carries a credential, so it produces a finding when it is
      read and none when the manifest puts it out of scope.
    - `README.md` is read by the engine (Markdown). The manifest's default parser
      list does not name `.md`, so the report has to pass the engine's own list
      or it would call a file it read unsupported.
    - `gen/out.py` and `logs/run.log` are ignored: outside the subject entirely,
      not "excluded" - an ignored file was never in the boundary.
    - `gone.py` was tracked and is deleted from the working tree: skipped, and in
      the denominator, because the commit had it.
    - `data.bin` has no parser: unsupported.
    """
    repo = new_repo(tmp_path)
    write(repo, "src/app.py", 'PASSWORD = "hunter2"\n\n\ndef f():\n    return 1\n')
    write(repo, "bin/tool.py", "def t():\n    return 2\n")
    write(repo, "README.md", "# Title\n\nProse.\n")
    write(repo, "data.bin", "\x00\x01binary\n")
    write(repo, "gen/out.py", "print('generated')\n")
    write(repo, "logs/run.log", "line\n")
    write(repo, "gone.py", "x = 1\n")
    write(repo, ".gitignore", "gen/\n*.log\n")
    commit(repo)
    # deleted from the working tree and still in the index: that is the state a
    # tracked file is in when someone removes it without staging the removal
    (repo / "gone.py").unlink()
    return repo


def rollup_of(repo: Path):
    """The rollup an analysis run that read every eligible file would produce."""
    manifest = build_manifest(repo, engine={"parsers": analysable_extensions()})
    analysis = {
        path: "analysed"
        for path, state in manifest.final_states.items()
        if state == "eligible"
    }
    return rollup(manifest, analysis=analysis), manifest


# --- 1. the number the report prints is the rollup's number -----------------

def test_the_report_prints_the_rollup_states(tmp_path: Path):
    repo = boundary_repo(tmp_path)
    report = analyse_project(repo, include_review=False)
    view, manifest = rollup_of(repo)

    coverage = report["coverage"]
    assert coverage["six_state"]["states"] == view.states, (
        "the report's six states are the rollup's six states, or the report is "
        "counting something the manifest did not"
    )
    assert coverage["six_state"]["denominator"] == view.subject_denominator == 6
    assert coverage["files_total"] == view.subject_denominator
    assert coverage["files_analysed"] == view.states["Analysed"] == 3
    assert coverage["six_state"]["pending_count"] == 0
    assert coverage["six_state"]["equation_complete"] is True


def test_the_report_says_what_it_read(tmp_path: Path):
    repo = boundary_repo(tmp_path)
    report = analyse_project(repo, include_review=False)
    _, manifest = rollup_of(repo)

    contract = report["coverage"]["input_contract"]
    assert contract["source_kind"] == "working_tree"
    assert contract["subject_hash"] == manifest.subject_hash, (
        "the report carries the identity of the tree it read, not a hash of its "
        "own recomputation"
    )
    assert contract["analyser_digest"] == manifest.analyser_digest
    assert contract["head"] == manifest.head


# --- 2. the boundary is the tree's, and the report follows it ---------------

def test_the_boundary_is_the_trees_own(tmp_path: Path):
    repo = boundary_repo(tmp_path)
    report = analyse_project(repo, include_review=False)
    catalogue = {row["path"] for row in report["files"]}

    assert "bin/tool.py" in catalogue, (
        "a tracked source in a directory the walk skipped by name is inside the "
        "boundary, and the report has to read it"
    )
    assert "gen/out.py" not in catalogue, "an ignored file was never in the subject"
    assert "logs/run.log" not in catalogue
    assert "gone.py" not in catalogue, "a deleted file has no content to catalogue"

    coverage = report["coverage"]
    states = coverage["six_state"]["states"]
    assert states["Analysed"] == 3
    assert states["Unsupported"] == 2, "data.bin has no parser, and neither does .gitignore"
    assert states["Skipped"] == 1, "gone.py was deleted"
    assert coverage["six_state"]["by_path"]["gone.py"] == "Skipped"
    assert coverage["six_state"]["reasons"]["gone.py"] == "deleted"
    assert "gen/out.py" not in coverage["six_state"]["by_path"], (
        "an ignored file was never in the boundary, so it is in none of the six"
    )


# --- 3. the report follows the manifest, not the tree -----------------------

def test_a_changed_manifest_changes_the_report(tmp_path: Path, monkeypatch):
    repo = boundary_repo(tmp_path)
    real = scanner._inventory_inputs

    def one_file_excluded(project_path):
        manifest, note = real(project_path)
        # the tree still has src/app.py; the manifest says a rule put it out
        manifest.final_states["src/app.py"] = "rule_excluded"
        manifest.refusal_reasons["src/app.py"] = "generated"
        return manifest, note

    monkeypatch.setattr(scanner, "_inventory_inputs", one_file_excluded)
    report = analyse_project(repo, include_review=False)

    coverage = report["coverage"]
    assert coverage["six_state"]["states"]["Excluded"] == 1, (
        "the report reads the manifest's states; a file the manifest excludes is "
        "excluded in the report even though it is on disk"
    )
    assert coverage["six_state"]["by_path"]["src/app.py"] == "Excluded"
    assert coverage["six_state"]["states"]["Analysed"] == 2
    assert not [row for row in report["findings"] if row.get("file") == "src/app.py"], (
        "a file the manifest excluded is not read, so it carries no finding: the "
        "report followed the manifest instead of counting the tree again"
    )


# --- 4. a manifest that does not close fails the report --------------------

def test_a_manifest_that_does_not_close_fails_the_report(tmp_path: Path, monkeypatch):
    repo = boundary_repo(tmp_path)
    real = scanner._inventory_inputs

    def a_file_nobody_counted(project_path):
        manifest, note = real(project_path)
        # a state for a path the manifest's own counts never saw
        manifest.final_states["src/ghost.py"] = "eligible"
        return manifest, note

    monkeypatch.setattr(scanner, "_inventory_inputs", a_file_nobody_counted)
    with pytest.raises(RollupError) as error:
        analyse_project(repo, include_review=False)
    assert "does not close" in str(error.value), (
        "the report must fail rather than print a number beside a manifest that "
        "disagrees with it"
    )


# --- 4b. outside the six is not outside the analysis -----------------------

def test_a_symlinked_source_is_still_read(tmp_path: Path):
    repo = boundary_repo(tmp_path)
    # untracked and not ignored: the manifest records it as a symlink whose
    # target is a real file inside the boundary
    (repo / "linked_app.py").symlink_to("src/app.py")

    report = analyse_project(repo, include_review=False)
    found = {row["file"] for row in report["findings"]}

    assert "src/app.py" in found
    assert "linked_app.py" in found, (
        "a link to a source inside the boundary is read under its own path: a "
        "report that drops it looks clean instead of partial"
    )
    coverage = report["coverage"]
    assert coverage["symlinks"]["analysed"] == 1
    assert coverage["six_state"]["states"]["Analysed"] == 3, (
        "a symlink has its own denominator and is not one of the six"
    )
    assert "linked_app.py" not in coverage["six_state"]["by_path"]


def test_a_submodule_is_named_not_dropped(tmp_path: Path):
    repo = boundary_repo(tmp_path)
    head = git(repo, "rev-parse", "HEAD").strip()
    # a gitlink without a real submodule: the index entry is what the manifest reads
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{head},vendor/lib")

    report = analyse_project(repo, include_review=False)
    rows = report["coverage"]["submodules_not_read"]

    assert [row["path"] for row in rows] == ["vendor/lib"]
    assert rows[0]["read"] is False
    assert rows[0]["reason"] == "submodule_not_initialised"
    assert "vendor/lib" not in report["coverage"]["six_state"]["by_path"], (
        "a submodule is outside the six, and it is named rather than left out"
    )


# --- 4c. one content at two locations is one finding ------------------------

def test_a_second_location_is_an_occurrence_not_a_finding(tmp_path: Path):
    repo = boundary_repo(tmp_path)
    (repo / "linked_app.py").symlink_to("src/app.py")
    (repo / "copy_app.py").write_text('PASSWORD = "hunter2"\n\n\ndef f():\n    return 1\n')

    report = analyse_project(repo, include_review=False)
    rows = report["findings"]
    occurrences = [row for row in rows if row.get("occurrence_of")]

    assert len(rows) == 3, "three rows: the copy, the source and the link"
    assert len(occurrences) == 2, "the link and the source are occurrences of the copy"
    assert {row["occurrence_of"] for row in occurrences} == {"copy_app.py"}
    assert report["summary"]["findings_distinct"] == 1
    assert report["summary"]["finding_occurrences"] == 2, (
        "a second location of the same content is an occurrence, not a second "
        "finding: a baseline that counted both would compare one thing to itself"
    )
    for risk in report["risks"]:
        assert risk["occurrence_finding_ids"] == sorted(
            row["id"] for row in occurrences
        ), "each risk names which of the findings it cites are occurrences"


# --- 4d. the coverage arithmetic closes, in the block and in the prose ------

def test_the_coverage_arithmetic_closes(tmp_path: Path):
    report = analyse_project(boundary_repo(tmp_path), include_review=False)
    coverage = report["coverage"]

    assert (
        coverage["files_total"]
        == coverage["files_analysed"]
        + coverage["files_not_analysed"]
        + coverage["files_discovery_only"]
    ), (
        "the three published buckets are the total: a narrative that reads the "
        "first two and stops leaves the discovery-only files out"
    )
    states = coverage["six_state"]["states"]
    assert sum(states.values()) == coverage["files_total"]
    assert (
        coverage["files_not_analysed"] + coverage["files_discovery_only"]
        == coverage["files_total"] - coverage["files_analysed"]
    )


def test_the_published_counts_close():
    """The README's own measurement has to add up, not just the code's."""
    import re

    text = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    line = next(
        (
            paragraph
            for paragraph in text.split("\n\n")
            if "Gate 1 last mile" in paragraph
        ),
        "",
    )
    assert line, "the gate 1 last mile line is missing from the README"
    triples = re.findall(
        r"(\d+) total, (\d+) analysed, (\d+) not analysed", line
    )
    assert len(triples) == 2, f"expected a before and an after count, found {triples}"
    for total, analysed, not_analysed in triples:
        assert int(total) == int(analysed) + int(not_analysed), (
            f"{total} total, {analysed} analysed and {not_analysed} not analysed do "
            "not add up: the prose has to close the same way the states do"
        )


# --- 5. a source with no manifest says which boundary it used --------------

def test_a_plain_directory_declares_its_boundary(tmp_path: Path):
    """A plain directory now has a manifest of its own, under the directory contract.

    It used to have none: it was refused, the report fell back to the walk, and the
    boundary was declared as `directory_walk`. The owner ruled that refusal out, so
    the source is read under `source_kind=directory` and the report carries its
    inventory, its denominator and its exclusions rather than a walk's numbers.
    """
    plain = tmp_path / "plain"
    write(plain, "app.py", "def f():\n    return 1\n")
    write(plain, "notes.unknownext", "text\n")

    report = analyse_project(plain, include_review=False)
    coverage = report["coverage"]

    assert coverage["input_contract"]["boundary"] == "manifest"
    assert coverage["input_contract"]["source_kind"] == "directory"
    assert coverage["input_contract"]["head"] == "no_git"
    assert coverage["six_state"]["denominator"] == 2
    assert coverage["files_total"] == 2
