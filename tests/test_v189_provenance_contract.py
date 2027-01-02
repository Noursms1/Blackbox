"""The report's provenance contract, and the four locks that hold it.

The owner's rule: every number in the report has one of four provenance states,
not two. ``stale`` is not ``unverified``; an unverified number is not printed at
all; a carried number with no commit is not a verified one; and a dirty tree is
not its commit. Each of those is a test here, and each fails on the tree before
this change in the way it describes.

The four states are exercised against the records the repository actually holds:
the arsenal analysis records (tree, commit, date, engine and config all
recorded) and Ruby on discourse (the commit was never recorded and the
re-measurement did not complete). The weakest row proves the rule.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from blackbox import capability, provenance
from blackbox.export import build_export, read_export, validate_export
from blackbox.ledger.export import CSV_COLUMNS, export_csv, export_sarif
from blackbox.reports import write_bundle, write_html
from blackbox.scanner import analyse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_sample"
REPO_ROOT = Path(__file__).resolve().parents[1]

ENGINE = ("0.8.7", "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678")


@pytest.fixture(scope="module")
def report() -> dict:
    return analyse_project(FIXTURE)


@pytest.fixture(scope="module")
def block(report) -> dict:
    return report["provenance"]


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    ).stdout


def _checkout(root: Path) -> None:
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "provenance@example.invalid")
    _git(root, "config", "user.name", "provenance test")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "the tree as it was")


# 1. a number without provenance fails
def test_a_number_without_provenance_fails(report, block):
    assert provenance.validate_block(block) == []
    assert provenance.validate_measurements(
        block, report["measurements"], expected=provenance.numeric_keys(report)
    ) == []

    missing = list(report["measurements"])
    dropped = missing.pop()
    problems = provenance.validate_measurements(
        block, missing, expected=provenance.numeric_keys(report)
    )
    assert any(dropped["key"] in problem for problem in problems), problems
    assert any("no provenance row answers it" in problem for problem in problems)

    # A row that names an entry the block does not hold is the same failure.
    dangling = list(report["measurements"])
    dangling[0] = {**dangling[0], "provenance_id": "PB-0000000000000000"}
    problems = provenance.validate_measurements(block, dangling)
    assert any("no provenance entry" in problem for problem in problems)


def test_the_writers_refuse_a_report_whose_numbers_do_not_resolve(report, tmp_path):
    # A row dropped from the report: the number is still printed, so the bundle
    # refuses to write it. The export cannot know what the report prints, so its
    # own lock is the dangling reference below.
    broken = dict(report)
    broken["measurements"] = report["measurements"][1:]
    with pytest.raises(ValueError):
        write_bundle(broken, tmp_path / "bundle", unlabeled=True)

    dangling = dict(report)
    dangling["measurements"] = [
        {**report["measurements"][0], "provenance_id": "PB-0000000000000000"},
        *report["measurements"][1:],
    ]
    with pytest.raises(ValueError):
        build_export(dangling)


# 2. an unverified entry that carries a current value fails
def test_an_unverified_entry_that_carries_a_current_value_fails(block):
    discourse = next(
        entry for entry in block["entries"] if entry["state"] == "unverified"
    )
    assert discourse["reasons"], "the unverified entry must name its reason"

    row = provenance.row("capability.ruby.discourse", discourse["provenance_id"], numerator=9.13, unit="percent")
    problems = provenance.validate_measurements(block, [row])
    assert any("the number is not printed" in problem for problem in problems), problems

    silent = provenance.row("capability.ruby.discourse", discourse["provenance_id"], unit="percent")
    assert provenance.validate_measurements(block, [silent]) == []


# 3. a carried number with no commit drops to unverified
def test_a_carried_number_with_no_commit_drops_to_unverified():
    entry = provenance.carried(
        subject="a benchmark",
        tree="some corpus",
        commit=None,
        measured_at="2026-12-01T00:00:00Z",
        engine_version="0.8.6",
        engine_commit="3788f0a",
        config={"command": "measure"},
    )
    assert entry["state"] == "unverified"
    assert "corpus_commit_not_recorded" in entry["reasons"]
    assert provenance.validate_entry(entry) == []


def test_a_carried_entry_that_claims_verified_without_a_commit_is_refused():
    entry = provenance.carried(
        subject="a benchmark",
        tree="some corpus",
        commit="",
        measured_at="2026-12-01T00:00:00Z",
        engine_version="0.8.6",
        engine_commit="3788f0a",
        config={"command": "measure"},
    )
    forged = {**entry, "state": "carried_verified"}
    body = {key: value for key, value in forged.items() if key != "provenance_id"}
    forged["provenance_id"] = "PB-" + provenance._digest(body)
    problems = provenance.validate_entry(forged)
    assert any("records its commit" in problem for problem in problems), problems


def test_the_first_example_is_ruby_on_discourse(block):
    entry = next(
        item
        for item in block["entries"]
        if item["subject"].startswith("Ruby call layer on discourse")
    )
    assert entry["state"] == "unverified"
    assert set(entry["reasons"]) == {"corpus_commit_not_recorded", "remeasurement_incomplete"}
    # No current value anywhere in the entry, and the old figures are isolated
    # with their own tree and their own (unrecorded) date.
    assert "values" not in entry
    last = entry["last_measurement"]
    assert last["tree"] and "commit" in last and "measured_at" in last
    assert last["commit"] is None and last["measured_at"] is None
    assert last["figures"]

    rows = [row for row in block["entries"] if row["provenance_id"] == entry["provenance_id"]]
    assert len(rows) == 1


# 4. a dirty tree whose manifest hash differs from its commit is caught
def test_a_dirty_tree_whose_manifest_differs_from_its_commit_is_caught(tmp_path):
    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "app.py").write_text("print('hello')\n", encoding="utf-8")
    _checkout(tree)

    clean = analyse_project(tree)
    clean_entry = clean["provenance"]["entries"][0]
    assert clean_entry["state"] == "measured_this_run"
    assert clean_entry["source"]["dirty"] is False
    assert clean_entry["source"]["commit"]
    assert (
        clean_entry["source"]["commit_manifest_sha256"]
        == clean_entry["source"]["manifest_sha256"]
    )

    (tree / "app.py").write_text("print('hello, world')\n", encoding="utf-8")
    dirty = analyse_project(tree)
    dirty_entry = dirty["provenance"]["entries"][0]
    assert dirty_entry["source"]["dirty"] is True
    assert dirty_entry["source"]["commit"] == clean_entry["source"]["commit"]
    assert (
        dirty_entry["source"]["manifest_sha256"]
        != clean_entry["source"]["manifest_sha256"]
    )
    assert dirty_entry["source"]["commit_manifest_sha256"] is None
    assert provenance.validate_entry(dirty_entry) == []

    # The tree moved under the commit, and an entry that claims otherwise is the
    # thing this lock exists to catch: clean at a commit it no longer matches.
    forged = json.loads(json.dumps(dirty_entry))
    forged["source"]["dirty"] = False
    forged["source"]["commit_manifest_sha256"] = clean_entry["source"]["commit_manifest_sha256"]
    body = {key: value for key, value in forged.items() if key != "provenance_id"}
    forged["provenance_id"] = "PB-" + provenance._digest(body)
    problems = provenance.validate_entry(forged)
    assert any("a dirty tree cannot be reported as its commit" in problem for problem in problems), problems


# stale is not unverified
def test_stale_keeps_its_value_and_unverified_keeps_none():
    record = next(
        item for item in capability.load() if item["id"] == "arsenal-2026-12-24T195953Z"
    )
    entries, rows = capability.classify_all(
        [record], engine_version=ENGINE[0], engine_commit=ENGINE[1]
    )
    entry = entries[0]
    assert entry["state"] == "stale"
    assert {item["what"] for item in entry["invalidated_by"]} == {"engine"}
    assert rows and all(row["numerator"] is not None for row in rows)
    assert provenance.validate_entry(entry) == []


def test_a_record_measured_by_the_running_engine_is_carried_verified():
    record = next(
        item for item in capability.load() if item["id"] == "arsenal-2026-12-25T055855Z"
    )
    engine = record["engine"]
    entries, rows = capability.classify_all(
        [record], engine_version=engine["version"], engine_commit=engine["commit"]
    )
    assert entries[0]["state"] == "carried_verified"
    assert rows and all(row["numerator"] is not None for row in rows)
    assert provenance.validate_entry(entries[0]) == []


def test_a_record_superseded_by_a_newer_tree_is_stale_on_the_tree():
    records = capability.load()
    entries, _ = capability.classify_all(
        records,
        engine_version="0.8.6",
        engine_commit="3788f0aee96bed1e28c6ca2c3d4369017994394b",
    )
    superseded = next(entry for entry in entries if entry["source"]["commit"] == "8f7f72aabcf55c346b8613e81c3996e665f31aaa")
    assert superseded["state"] == "stale"
    assert any(item["what"] == "tree" for item in superseded["invalidated_by"])


# a date is not an expiry
def test_a_date_is_not_an_expiry(block):
    measured = block["entries"][0]
    assert "valid_until" not in measured["source"]

    expired = json.loads(json.dumps(measured))
    expired["source"]["valid_until"] = "2026-01-01T00:00:00Z"
    body = {key: value for key, value in expired.items() if key != "provenance_id"}
    expired["provenance_id"] = "PB-" + provenance._digest(body)
    problems = provenance.validate_entry(expired)
    assert any("valid_until is refused" in problem for problem in problems), problems

    # An old measurement is still a measurement: age alone does not demote it.
    old = json.loads(json.dumps(measured))
    old["source"]["measured_at"] = "2020-01-01T00:00:00Z"
    body = {key: value for key, value in old.items() if key != "provenance_id"}
    old["provenance_id"] = "PB-" + provenance._digest(body)
    assert provenance.validate_entry(old) == []


def test_the_engine_that_cannot_name_its_commit_claims_no_measurement(report):
    unnamed = json.loads(json.dumps({k: v for k, v in report.items() if k != "provenance"}))
    block = provenance.attach(unnamed, FIXTURE, engine=("0.8.7", ""))
    measured = block["entries"][0]
    assert measured["state"] == "unverified"
    assert "engine_commit_not_recorded" in measured["reasons"]
    assert all(row["numerator"] is None for row in unnamed["measurements"])
    assert all(row["denominator"] is None for row in unnamed["measurements"])


def test_the_block_is_written_once_and_every_number_references_it(report, block):
    rows = report["measurements"] + report["capability_measurements"]
    assert rows
    for row in rows:
        assert provenance.resolve(block, row["provenance_id"]) is not None, row["key"]
    # One entry for the tree, one per capability record: the tree, the commit and
    # the date are written once, not beside every number.
    assert len(block["entries"]) < len(rows)
    assert len({row["key"] for row in rows}) == len(rows)


def test_the_page_shows_the_state_and_the_reason_and_prints_no_unverified_value(report, tmp_path):
    out = tmp_path / "report.html"
    write_html(report, out)
    page = out.read_text(encoding="utf-8")

    assert "Where every number comes from" in page
    assert "unverified" in page
    assert "stale" in page
    assert "measured this run" in page
    # The discourse figures are not printed: the reason stands where they would be.
    assert "9.13" not in page
    assert "corpus_commit_not_recorded" not in page, "the page prints the sentence, not the code"
    assert "the corpus tree&#x27;s commit was never recorded" in page
    assert "not printed" in page


def test_the_csv_and_sarif_carry_the_id_or_the_essential_fields(report, tmp_path):
    bundle = tmp_path / "bundle"
    written = write_bundle(report, bundle, unlabeled=True)
    files_csv = (bundle / "files.csv").read_text(encoding="utf-8-sig").splitlines()
    header = files_csv[0].split(",")
    assert "provenance_id" in header and "provenance_state" in header
    row = dict(zip(header, files_csv[1].split(",")))
    assert provenance.resolve(report["provenance"], row["provenance_id"]) is not None
    assert row["provenance_state"] == "measured_this_run"
    assert {path.name for path in written} >= {"report.json", "files.csv"}

    # The JSON artefact carries the whole block; the page and the CSVs carry the id.
    written_report = json.loads((bundle / "report.json").read_text(encoding="utf-8"))
    assert written_report["provenance"]["scheme"] == provenance.SCHEME
    assert written_report["measurements"] == report["measurements"]

    items = [
        {
            "id": 1,
            "path": "app.py",
            "reason_code": "DEP-VULN",
            "title": "a dependency",
            "severity": 4,
            "exposure": 2,
            "centrality": 2,
            "confidence": 0.8,
            "priority_score": 7.0,
            "status": "DETECTED",
            "first_seen_scan": 1,
            "last_seen_scan": 1,
            "last_line": 3,
            "last_excerpt": "x",
            "fingerprint": "abc",
        }
    ]
    sarif_path = tmp_path / "ledger.sarif"
    export_sarif(items, project="p", out=sarif_path)
    result = json.loads(sarif_path.read_text(encoding="utf-8"))["runs"][0]["results"][0]
    assert result["properties"]["provenanceState"] == "unverified"
    assert result["properties"]["provenanceReason"] == "scan_provenance_not_recorded"

    csv_path = tmp_path / "ledger.csv"
    export_csv(items, project="p", out=csv_path)
    header = csv_path.read_text(encoding="utf-8-sig").splitlines()[0].split(",")
    assert header[20:23] == ["provenance_id", "provenance_state", "provenance_reason"]
    # The five columns after the carriers are the facts the state rests on.
    assert header[23:] == [
        "provenance_tree_commit",
        "provenance_tree_dirty",
        "provenance_engine_version",
        "provenance_engine_commit",
        "provenance_tree_manifest_sha256",
    ]
    assert set(CSV_COLUMNS) == set(header)


def test_the_export_is_v2_and_a_v1_document_is_read_as_v1(report):
    document = build_export(report, input_label="legacy_sample", exported_at="2026-12-25T00:00:00Z")
    assert document["schema"] == "blackbox.export/v2"
    assert validate_export(document) == []
    assert document["provenance"]["scheme"] == provenance.SCHEME
    assert document["measurements"] == report["measurements"]
    assert read_export(document)["schema_read_as"].startswith("blackbox.export/v2")

    legacy = {
        "schema": "blackbox.export/v1",
        "schema_version": "1.0.0",
        "generator": {"product": "BLACKBOX", "version": "0.8.5"},
        "run": {"input": "x", "exported_at": "2026-12-01T00:00:00Z", "report_sha256": "0", "engine_commit": ""},
        "claim_vocabulary": {},
        "summary": {"total_files": 1, "legacy_files": 0, "findings": 0, "risks": 0, "evidence": 0, "graph_nodes": 0, "graph_edges": 0},
        "findings": [],
        "evidence": [],
        "call_graph": {"nodes": [], "edges": []},
        "risks": [],
        "provenance": {"engine": "blackbox", "product_version": "0.8.5", "method": "the engine's own report"},
    }
    assert validate_export(legacy) == []
    read = read_export(legacy)
    assert read["schema_read_as"].startswith("blackbox.export/v1")
    assert read["provenance"]["entries"] == []
    assert read["provenance"]["document"]["product_version"] == "0.8.5"


def test_a_document_that_names_no_schema_is_read_as_the_first_one():
    read = read_export({"provenance": {"engine": "blackbox", "product_version": "0.8.4", "method": "x"}})
    assert "no schema version" in read["schema_read_as"]
    assert read["provenance"]["entries"] == []


def test_the_engine_identity_is_resolved_before_the_git_fallback(monkeypatch):
    monkeypatch.setenv("BLACKBOX_ENGINE_COMMIT", "deadbeef" * 5)
    version, commit = provenance.engine_identity()
    assert commit == "deadbeef" * 5
    assert version.startswith("0.8.")


# The measurement's identity is the analyser, not the engine's commit
def _read_factory(extra: str | None = None):
    def read(path: str) -> str | None:
        target = REPO_ROOT / path
        if not target.is_file():
            return None
        text = target.read_text(encoding="utf-8")
        return text + "\n# an edit in this test\n" if path == extra else text

    return read


def _newest_record():
    return next(
        item for item in capability.load() if item["id"] == "arsenal-2026-12-25T055855Z"
    )


def test_a_digest_carries_the_algorithm_it_was_computed_with():
    from blackbox import analyser_digest

    for family, languages in analyser_digest.FAMILIES.items():
        for language in languages:
            current = analyser_digest.current(family, language)
            assert current["scheme"] == analyser_digest.SCHEME
            assert current["digest"].startswith("AD-")
            assert current["sources"] and current["config"]


def test_the_version_and_the_report_are_outside_the_digest():
    from blackbox import analyser_digest

    outside = {"blackbox/__init__.py", "blackbox/reports.py", "blackbox/export.py", "blackbox/scanner.py"}
    for family, languages in analyser_digest.FAMILIES.items():
        for language, spec in languages.items():
            assert not (set(spec["modules"]) & outside), (family, language)
    current = analyser_digest.current("call_graph", "ruby")
    assert "version" not in current["config"]
    again = analyser_digest.from_tree(
        "call_graph",
        "ruby",
        read=_read_factory(),
        dependencies=current["dependencies"],
    )
    assert again["digest"] == current["digest"]


def test_a_change_in_another_language_does_not_move_this_language_digest():
    from blackbox import analyser_digest

    ruby = analyser_digest.from_tree("call_graph", "ruby", read=_read_factory(), dependencies={})
    ruby_after_a_php_edit = analyser_digest.from_tree(
        "call_graph", "ruby", read=_read_factory("blackbox/callgraph_php.py"), dependencies={}
    )
    php = analyser_digest.from_tree("call_graph", "php", read=_read_factory(), dependencies={})
    php_after_a_php_edit = analyser_digest.from_tree(
        "call_graph", "php", read=_read_factory("blackbox/callgraph_php.py"), dependencies={}
    )
    assert ruby["digest"] == ruby_after_a_php_edit["digest"]
    assert php["digest"] != php_after_a_php_edit["digest"]


def test_the_engine_commit_moving_does_not_invalidate_an_unchanged_analyser():
    # A record measured by the analyser as it is in this tree, printed by a later
    # engine commit: the commit moved and the analyser did not, so the number is
    # still the measurement it was. The record's engine commit is the tree's own
    # HEAD rather than a commit in the past, because the analyser has moved since
    # every recorded run and the case under test is the one where it has not.
    head = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    record = dict(_newest_record())
    record["engine"] = {"version": "0.8.6", "commit": head}

    entries, rows = capability.classify_all(
        [record], engine_version="9.9.9", engine_commit="f" * 40
    )
    entry = entries[0]
    assert entry["state"] == "carried_verified"
    assert entry["invalidated_by"] == []
    assert entry["engine_moved"]["now"] == f"9.9.9@{'f' * 40}"
    assert entry["engine_moved"]["was"] == f"0.8.6@{head}"
    assert entry["engine_moved"]["digests_unchanged"]
    assert rows and all(row["numerator"] is not None for row in rows)
    assert provenance.validate_entry(entry) == []


def test_a_changed_analyser_makes_the_record_stale_and_names_both_digests(monkeypatch):
    from blackbox import analyser_digest

    real = analyser_digest.current_set

    def moved(pairs):
        out = real(pairs)
        return {key: {**value, "digest": "AD-0000000000000000"} for key, value in out.items()}

    monkeypatch.setattr(analyser_digest, "current_set", moved)
    entries, _ = capability.classify_all(
        [_newest_record()], engine_version="0.8.7", engine_commit="f" * 40
    )
    entry = entries[0]
    assert entry["state"] == "stale"
    invalidator = entry["invalidated_by"][0]
    assert invalidator["what"] == "engine"
    assert "AD-" in invalidator["was"] and "AD-0000000000000000" in invalidator["now"]
    assert entry["engine_moved"] is None


def test_an_old_record_is_judged_by_the_analyser_at_its_own_engine_commit():
    from blackbox import analyser_digest

    record = next(
        item for item in capability.load() if item["id"] == "arsenal-2026-12-24T195953Z"
    )
    derived = analyser_digest.at_commit_set(
        analyser_digest.families_for(record["families"]), record["engine"]["commit"]
    )
    assert derived is not None
    assert all(value["digest"].startswith("AD-") for value in derived.values())
    entries, _ = capability.classify_all(
        capability.load(), engine_version="0.8.7", engine_commit="f" * 40
    )
    oldest = next(entry for entry in entries if entry["source"]["commit"] == record["commit"])
    assert oldest["state"] == "stale"
    assert {item["what"] for item in oldest["invalidated_by"]} == {"engine", "tree"}


def test_a_record_whose_engine_commit_cannot_be_derived_stays_stale(monkeypatch):
    from blackbox import analyser_digest

    monkeypatch.setattr(analyser_digest, "at_commit_set", lambda pairs, commit: None)
    entries, _ = capability.classify_all(
        [_newest_record()], engine_version="0.8.7", engine_commit="f" * 40
    )
    entry = entries[0]
    assert entry["state"] == "stale"
    assert [item["what"] for item in entry["invalidated_by"]] == ["engine"]
    assert entry["engine_moved"] is None


def test_the_discourse_row_is_not_repaired_by_the_digest():
    from blackbox import analyser_digest

    record = next(item for item in capability.load() if item["id"] == "call-graph-ruby-discourse")
    entries, rows = capability.classify_all(
        [record], engine_version="0.8.7", engine_commit="f" * 40
    )
    entry = entries[0]
    assert entry["state"] == "unverified"
    assert set(entry["reasons"]) == {"corpus_commit_not_recorded", "remeasurement_incomplete"}
    assert entry["source"]["digests"] is None
    assert rows and all(row["numerator"] is None for row in rows)
    assert analyser_digest.families_for(record["families"]) == {"call_graph": ["go", "java", "php", "python", "ruby"]}
