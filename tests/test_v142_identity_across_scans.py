"""A finding keeps its identity when the source changes, and says when it cannot.

The identity was the shape before this file existed, but only in the report. The
ledger - the place a finding is remembered from one scan to the next, and the
place a baseline or a delta would read - keyed an item on its reason code, its
path and its excerpt, so a file that moved produced a new item and a closed one,
and two different findings that shared a line were merged into one row without a
word. Both are the same defect from opposite sides: an identity that is not the
finding.

What is held here:

- a line inserted above a finding does not change its item, its row or its id;
- a file renamed or moved does not change it either;
- an edit to the code itself does: one new item, one closed, which is the truth;
- two different findings in one file keep two ids;
- two findings the content genuinely cannot separate keep two ids as well, and
  the identity says so instead of choosing one;
- the fixture's own numbers: seven findings, seven items, where the old key kept
  five.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox import storage
from blackbox.identity import assign, fingerprint_of
from blackbox.ledger.store import list_items, set_item_status
from blackbox.scan import scan_project
from blackbox.scanner import analyse_project

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "legacy_sample"

ADO = 'Set cn = Server.CreateObject("ADODB.Connection")\n'


def _items(db: Path, project: str = "p") -> list[dict]:
    conn = storage.open_db(db)
    try:
        return list_items(conn, project_name=project)
    finally:
        conn.close()


def _project(tmp_path: Path, name: str = "proj") -> Path:
    project = tmp_path / name
    project.mkdir()
    return project


def _scan(project: Path, db: Path, name: str = "p") -> dict:
    return scan_project(project, project_name=name, db=db)


def _by_fingerprint(items: list[dict]) -> dict[str, dict]:
    return {str(item["fingerprint"]): item for item in items}


# --- the source moves, the finding does not ---------------------------------


def test_an_item_keeps_its_row_when_lines_move_above_it(tmp_path: Path):
    project = _project(tmp_path)
    (project / "app.asp").write_text(ADO, encoding="utf-8")
    db = tmp_path / "bb.db"

    first = _scan(project, db)
    before = _items(db)
    assert before

    # Five blank lines above the finding: the line number moves, the code does not.
    (project / "app.asp").write_text("\n\n\n\n\n" + ADO, encoding="utf-8")
    second = _scan(project, db)
    after = _items(db)

    assert {i["id"] for i in after} == {i["id"] for i in before}
    assert {i["fingerprint"] for i in after} == {i["fingerprint"] for i in before}
    assert {i["first_seen_scan"] for i in after} == {i["first_seen_scan"] for i in before}
    assert after[0]["last_line"] != before[0]["last_line"], "the line did not move, so this proves nothing"
    assert second["ledger_new"] == 0
    assert second["ledger_resolved"] == 0
    assert second["scan_id"] != first["scan_id"]


def test_an_item_keeps_its_row_when_the_file_is_renamed(tmp_path: Path):
    project = _project(tmp_path)
    (project / "app.asp").write_text(ADO, encoding="utf-8")
    db = tmp_path / "bb.db"

    _scan(project, db)
    before = _items(db)

    (project / "legacy").mkdir()
    (project / "app.asp").rename(project / "legacy" / "app_old.asp")
    second = _scan(project, db)
    after = _items(db)

    assert {i["fingerprint"] for i in after} == {i["fingerprint"] for i in before}
    assert {i["id"] for i in after} == {i["id"] for i in before}
    assert second["ledger_new"] == 0
    assert second["ledger_resolved"] == 0
    # The item follows the file: it is reported at its new path, not left behind.
    assert all(str(i["path"]).startswith("legacy/") for i in after)


def test_an_edit_to_the_code_is_a_new_item_and_a_closed_one(tmp_path: Path):
    project = _project(tmp_path)
    (project / "app.asp").write_text(ADO, encoding="utf-8")
    db = tmp_path / "bb.db"

    _scan(project, db)
    before = _items(db)

    # The call changes: a different mechanism, so a different finding.
    (project / "app.asp").write_text(
        'Set cn = CreateObject("ADODB.Connection")\nSet rs = cn.Execute("select 1")\n',
        encoding="utf-8",
    )
    second = _scan(project, db)
    after = _items(db)

    old = {i["fingerprint"] for i in before}
    open_now = {i["fingerprint"] for i in after if i["status"] == "DETECTED"}
    assert old & open_now == set(), "the edited statement kept its old identity"
    assert second["ledger_new"] == len(open_now) >= 1
    assert second["ledger_resolved"] == len(old) >= 1
    closed = [i for i in after if i["status"] == "RESOLVED_EXTERNALLY"]
    assert len(closed) == len(old), "the finding that was edited away is still open"


# --- two findings in one file ------------------------------------------------


def test_two_different_findings_in_one_file_keep_two_ids(tmp_path: Path):
    project = _project(tmp_path)
    (project / "app.asp").write_text(
        'Set a = CreateObject("ADODB.Connection")\n'
        'Set b = CreateObject("Scripting.FileSystemObject")\n',
        encoding="utf-8",
    )
    db = tmp_path / "bb.db"
    _scan(project, db)
    items = _items(db)

    same_kind = [i for i in items if i["reason_code"] == "COM-ACTIVEX"]
    # Three findings in one file, all of the same reason code: two rules on the
    # first statement and one on the second.
    assert len(same_kind) == 3, items
    assert len({i["fingerprint"] for i in same_kind}) == 3
    assert all(i["identity_status"] == "unique" for i in same_kind)
    by_line = {(i["last_line"], i["title"]) for i in same_kind}
    assert len(by_line) == 3


def test_two_indistinguishable_copies_are_two_ids_that_say_so(tmp_path: Path):
    project = _project(tmp_path)
    # The same statement twice: nothing in the content separates them.
    (project / "app.asp").write_text(ADO + ADO, encoding="utf-8")
    db = tmp_path / "bb.db"
    _scan(project, db)
    items = _items(db)

    # Two rules fire on the statement, so two shapes; each shape is in the file
    # twice, and the content cannot separate the copies.
    assert len(items) == 4, items
    assert len({i["fingerprint"] for i in items}) == 4
    shapes: dict[str, list[dict]] = {}
    for item in items:
        shapes.setdefault(str(item["identity_shape"]), []).append(item)
    assert len(shapes) == 2
    for shape, copies in shapes.items():
        assert len(copies) == 2
        assert {c["last_line"] for c in copies} == {1, 2}
        for copy in copies:
            assert copy["identity_status"] == "collision"
            assert int(copy["identity_occurrences"]) == 2
        assert len({c["fingerprint"] for c in copies}) == 2


def test_a_removed_twin_leaves_the_finding_and_keeps_the_shape(tmp_path: Path):
    project = _project(tmp_path)
    (project / "app.asp").write_text(ADO + ADO, encoding="utf-8")
    db = tmp_path / "bb.db"
    _scan(project, db)
    shapes_before = {str(i["identity_shape"]) for i in _items(db)}

    (project / "app.asp").write_text(ADO, encoding="utf-8")
    second = _scan(project, db)
    items = _items(db)

    open_items = [i for i in items if i["status"] not in {"RESOLVED_EXTERNALLY", "FILE_REMOVED"}]
    # Two shapes, one copy of each left: the finding is still there, twice over.
    assert len(open_items) == 2, "removing one copy closed the finding that is still there"
    # All four rows from the pair close - the copy that went, and the copy that
    # stayed, because its id no longer has to carry the place - and the two
    # shapes reopen under their own id. A delta that reads the id alone would
    # call this two fixes and two new findings, which is why it reads the shape.
    assert second["ledger_resolved"] == 4
    assert second["ledger_new"] == 2
    # The shape did not change - the statement is the same statement. What changed
    # is that it is no longer one of two, so the id no longer has to carry the
    # place, and the copy gets the shape as its id. That move is why a delta reads
    # the shape and not the id: see docs/FINDING_IDENTITY.md.
    assert {str(i["identity_shape"]) for i in open_items} == shapes_before
    assert all(i["identity_status"] == "unique" for i in open_items)
    assert {i["fingerprint"] for i in open_items} == shapes_before


def test_the_fixture_keeps_every_finding_it_reports(tmp_path: Path):
    """The old key merged two pairs on this fixture: seven findings, five items."""

    report = analyse_project(FIXTURE)
    db = tmp_path / "bb.db"
    scan_project(FIXTURE, project_name="legacy-sample", db=db)
    items = _items(db, "legacy-sample")

    assert len(report["findings"]) == 7
    assert len(items) == len(report["findings"]), [i["title"] for i in items]
    assert len({i["fingerprint"] for i in items}) == len(items)


# --- the upgrade from the previous rule --------------------------------------


def test_rows_from_the_previous_rule_are_rekeyed_once(tmp_path: Path):
    project = _project(tmp_path)
    (project / "app.asp").write_text(ADO, encoding="utf-8")
    db = tmp_path / "bb.db"
    _scan(project, db)

    conn = storage.open_db(db)
    rows = conn.execute("SELECT id FROM update_items ORDER BY id").fetchall()
    item_ids = [int(row["id"]) for row in rows]
    # Put the rows back the way the previous rule wrote them: a path-based key, no
    # shape, and an owner decision that must survive the upgrade.
    for position, item_id in enumerate(item_ids):
        conn.execute(
            "UPDATE update_items SET fingerprint = ?, identity_scheme = 'legacy', "
            "identity_shape = NULL, identity_status = 'unique', identity_occurrences = 1, "
            "owner = 'nour', decision_note = 'known, keep for now' WHERE id = ?",
            (f"{position:064d}", item_id),
        )
    conn.commit()
    conn.close()

    second = _scan(project, db)
    items = _items(db)

    assert len(items) == len(item_ids), "the upgrade opened items beside the old ones"
    assert {i["id"] for i in items} == set(item_ids)
    assert all(i["owner"] == "nour" for i in items)
    assert all(i["decision_note"] == "known, keep for now" for i in items)
    assert second["ledger_rekeyed"] == len(item_ids)
    assert second["ledger_new"] == 0
    assert second["ledger_resolved"] == 0

    # The audit says what happened, once, and the next scan does not repeat it.
    conn = storage.open_db(db)
    actions = [r["action"] for r in conn.execute("SELECT action FROM audit_log")]
    conn.close()
    assert actions.count("identity_rekeyed") == 1
    third = _scan(project, db)
    assert third["ledger_rekeyed"] == 0


# --- what the report says ----------------------------------------------------


def test_the_report_says_what_each_id_rests_on(tmp_path: Path):
    project = _project(tmp_path)
    (project / "app.asp").write_text(ADO + ADO, encoding="utf-8")
    report = analyse_project(project)

    evidence = [item for risk in report["risks"] for item in risk["evidence"]]
    assert evidence
    for item in evidence:
        assert item["identity_status"] in {"unique", "collision"}
        assert isinstance(item["identity_occurrences"], int)
        assert isinstance(item["identity_note"], str)

    collision = [item for item in evidence if item["identity_status"] == "collision"]
    assert collision, evidence
    note = collision[0]["identity_note"]
    assert "app.asp:1" in note and "app.asp:2" in note, note


def test_the_identity_is_the_same_on_every_run(tmp_path: Path):
    project = _project(tmp_path)
    (project / "app.asp").write_text(ADO + ADO, encoding="utf-8")
    db = tmp_path / "bb.db"
    _scan(project, db)
    first = [i["fingerprint"] for i in _items(db)]
    _scan(project, db)
    second = [i["fingerprint"] for i in _items(db)]
    assert first == second


def test_assign_gives_one_id_per_copy_and_none_shared():
    rows = [
        {"title": "t", "file": "a.py", "line": 1, "excerpt": "x = f(1)"},
        {"title": "t", "file": "a.py", "line": 9, "excerpt": "x = f(1)"},
        {"title": "t", "file": "b.py", "line": 1, "excerpt": "x = f(1)"},
        {"title": "t", "file": "b.py", "line": 2, "excerpt": "y = f(2)"},
    ]
    assigned = assign(rows)
    ids = [row["stable_id"] for row in assigned]
    assert len(set(ids)) == len(ids)
    assert len({row["fingerprint"] for row in assigned}) == 2
    # The two identical copies in one file are numbered, and the third file's
    # copy is separated by its own path.
    assert assigned[0]["stable_id"].startswith(assigned[0]["fingerprint"])
    # Two copies in one file are told apart by their order, and a copy in another
    # file by that file.
    assert assigned[0]["stable_id"].endswith("-1")
    assert assigned[1]["stable_id"].endswith("-2")
    assert assigned[2]["identity_status"] == "collision"
    assert assigned[3]["identity_status"] == "unique"
    assert fingerprint_of({"title": "t", "excerpt": "x = f(1)"}) == assigned[0]["fingerprint"]
