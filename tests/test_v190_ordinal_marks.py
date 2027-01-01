"""A hidden value carries an ordinal, and the number is not derived from the value.

The ruling this file holds (2 Jan 2027): the mark a client sees must not be computed from
the secret. What the client gets instead is a number per distinct value within one
engagement - `[REDACTED-1]`, `[REDACTED-2]` - so a value repeated in four places is
visibly one value, while the number itself says nothing about it.

What is asserted here:

- one number per value, the same number wherever that value appears, a new number for a
  new value, and a value written two ways counted once;
- the report carries the number and never the fingerprint or the key;
- the fingerprint and the number live in the evidence register, per engagement, with the
  key beside the database and not in it;
- a second run of the same engagement keeps its numbers, and two engagements never share
  a sequence or a key;
- a run with no engagement prints the plain marker and invents no number, and a register
  that has lost its key refuses rather than renumbering every value.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from blackbox import linkdigest
from blackbox.ledger.mapping import iter_secret_findings
from blackbox.redact import redact_text
from blackbox.redaction_marks import (
    MARK_DEFINITION,
    SCHEME,
    MarksKeyMissing,
    engagement_marks,
    key_path,
    open_marks,
)
from blackbox.reports import write_bundle
from blackbox.scanner import analyse_project

SECRET_A = "abcd1234secretvalue"
SECRET_B = "hunter2pass"
SECRET_C = "brandNewSecret555"

NUMBERED = re.compile(r"^\[REDACTED-(\d+)\]$")


def _tree(tmp_path: Path, files: dict[str, str]) -> Path:
    root = tmp_path / "tree"
    root.mkdir()
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


def _two_files(tmp_path: Path) -> Path:
    # One value written bare in a config line and quoted in code, one value of its own in
    # each file: the shape that shows a repeat and a new value at the same time.
    return _tree(
        tmp_path,
        {
            "app.env": f"API_KEY={SECRET_A}\nDB_PASSWORD={SECRET_B}\n",
            "app2.py": f'token = "{SECRET_A}"\npassword = "{SECRET_C}"\n',
        },
    )


def _bundle(
    tmp_path: Path, project: Path, engagement: str | None, name: str = "out"
) -> dict:
    db = tmp_path / "home" / "blackbox.db"
    with engagement_marks(engagement, db=db) as marks:
        report = analyse_project(project)
        write_bundle(report, tmp_path / name, marks=marks)
    return report


def _rows(db: Path) -> list[tuple]:
    conn = sqlite3.connect(db)
    try:
        return list(
            conn.execute(
                "SELECT e.name, m.ordinal, m.fingerprint, m.alg, m.value_definition,"
                " m.sightings FROM redaction_marks m"
                " JOIN redaction_engagements e ON e.id = m.engagement_id"
                " ORDER BY e.name, m.ordinal"
            )
        )
    finally:
        conn.close()


def _number(mark: str) -> int:
    found = NUMBERED.match(mark)
    assert found, f"not a numbered mark: {mark!r}"
    return int(found.group(1))


def test_the_same_value_carries_one_number_and_a_new_value_takes_the_next(tmp_path: Path):
    project = _two_files(tmp_path)
    db = tmp_path / "home" / "blackbox.db"
    with engagement_marks("acme", db=db) as marks:
        assert marks is not None
        env = iter_secret_findings((project / "app.env").read_text(encoding="utf-8"))
        py = iter_secret_findings((project / "app2.py").read_text(encoding="utf-8"))

    assert len(env) == 2 and len(py) == 2
    # The value written bare and the same value written quoted are one value.
    assert env[0]["match"] == py[0]["match"]
    assert _number(env[0]["match"]) == 1
    # Two other values are two values, and neither reuses the first number.
    assert {_number(env[1]["match"]), _number(py[1]["match"])} == {2, 3}
    # The mark is an ordinal and nothing else: no hex, no prefix of a digest.
    for finding in env + py:
        assert re.fullmatch(r"\[REDACTED-\d+\]", finding["match"]), finding["match"]


def test_the_report_carries_the_number_and_never_the_fingerprint_or_the_key(tmp_path: Path):
    project = _two_files(tmp_path)
    report = _bundle(tmp_path, project, "acme")

    assert report["redaction"]["scheme"] == SCHEME
    assert report["redaction"]["engagement"] == "acme"
    assert report["redaction"]["value_definition"] == MARK_DEFINITION

    out = tmp_path / "out"
    text = "".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in out.rglob("*")
        if path.is_file()
    )
    assert re.search(r"\[REDACTED-\d+\]", text)
    for value in (SECRET_A, SECRET_B, SECRET_C):
        assert value not in text

    rows = _rows(tmp_path / "home" / "blackbox.db")
    assert rows, "the register recorded nothing"
    for _, _, fingerprint, _, _, _ in rows:
        assert fingerprint not in text, "a fingerprint reached the report"
    key = key_path("acme", tmp_path / "home" / "blackbox.db").read_bytes()
    assert key not in text.encode("utf-8", errors="ignore")
    assert key.hex() not in text
    assert linkdigest.key_is_outside(out / "report.json", key)


def test_the_map_is_stored_in_the_evidence_register_per_engagement(tmp_path: Path):
    project = _two_files(tmp_path)
    _bundle(tmp_path, project, "acme")
    db = tmp_path / "home" / "blackbox.db"

    rows = _rows(db)
    assert [row[0] for row in rows] == ["acme"] * 3
    assert [row[1] for row in rows] == [1, 2, 3]
    for _, _, fingerprint, alg, definition, sightings in rows:
        assert re.fullmatch(r"[0-9a-f]{64}", fingerprint)
        assert alg.startswith("hmac-sha256:")
        assert definition == MARK_DEFINITION
        assert sightings >= 1

    key = key_path("acme", db)
    assert key.exists()
    assert oct(key.stat().st_mode & 0o777) == oct(0o600)
    # The key is outside the database, and the proof is the database's own bytes.
    assert linkdigest.key_is_outside(db, key.read_bytes())


def test_a_second_run_keeps_its_numbers_and_a_new_value_takes_the_next(tmp_path: Path):
    project = _two_files(tmp_path)
    first = _bundle(tmp_path, project, "acme", name="run1")
    numbers = sorted(
        {_number(mark) for mark in re.findall(r"\[REDACTED-\d+\]", json.dumps(first))}
    )
    assert numbers == [1, 2, 3]

    (project / "app.env").write_text(
        f"API_KEY={SECRET_A}\nDB_PASSWORD={SECRET_B}\nCLIENT_SECRET=newSecretOnlyHere\n",
        encoding="utf-8",
    )
    second = _bundle(tmp_path, project, "acme", name="run2")
    text = json.dumps(second)

    # The values that were already numbered keep their numbers.
    assert "API_KEY=[REDACTED-1]" in text
    # The new value takes the next number and none of the old ones.
    assert "CLIENT_SECRET=[REDACTED-4]" in text
    assert sorted({_number(m) for m in re.findall(r"\[REDACTED-\d+\]", text)}) == [1, 2, 3, 4]


def test_two_engagements_never_share_a_sequence_or_a_key(tmp_path: Path):
    project = _two_files(tmp_path)
    a = _bundle(tmp_path, project, "acme", name="a")
    b = _bundle(tmp_path, project, "beta", name="b")

    # Both engagements number their own values from the start: the numbers are not a
    # global counter, so the first value in each report is 1.
    assert "API_KEY=[REDACTED-1]" in json.dumps(a)
    assert "API_KEY=[REDACTED-1]" in json.dumps(b)

    db = tmp_path / "home" / "blackbox.db"
    rows = _rows(db)
    acme = {row[2] for row in rows if row[0] == "acme"}
    beta = {row[2] for row in rows if row[0] == "beta"}
    assert acme and beta and not (acme & beta), "one engagement's fingerprints reached another"

    key_a = key_path("acme", db).read_bytes()
    key_b = key_path("beta", db).read_bytes()
    assert key_a != key_b
    assert linkdigest.key_id(key_a) != linkdigest.key_id(key_b)


def test_a_run_without_an_engagement_prints_the_plain_marker_and_invents_no_number(
    tmp_path: Path,
):
    project = _two_files(tmp_path)
    report = _bundle(tmp_path, project, None)

    assert report["redaction"]["scheme"] == "unlabeled/1"
    assert "engagement" not in report["redaction"]
    text = json.dumps(report)
    assert "[REDACTED]" in text
    assert not re.search(r"\[REDACTED-\d+\]", text)
    # Nothing was recorded, because there was no engagement to record it against.
    assert not (tmp_path / "home" / "blackbox.db").exists()


def test_a_register_that_lost_its_key_refuses_instead_of_renumbering(tmp_path: Path):
    project = _two_files(tmp_path)
    _bundle(tmp_path, project, "acme")
    db = tmp_path / "home" / "blackbox.db"
    key_path("acme", db).unlink()

    with pytest.raises(MarksKeyMissing):
        open_marks("acme", db=db)
    # The refusal is not a state the next run can slip past by naming a new engagement:
    # the rows are still there and still have no key.
    assert [row[1] for row in _rows(db)] == [1, 2, 3]


def test_a_mark_is_not_a_secret_so_a_second_pass_does_not_number_it(tmp_path: Path):
    db = tmp_path / "home" / "blackbox.db"
    with engagement_marks("acme", db=db) as marks:
        assert marks is not None
        first = redact_text(f"password = '{SECRET_A}'")
        assert first == "password = '[REDACTED-1]'"
        # A second pass over a report that already carries the number is not a new value.
        assert redact_text(first) == first
        assert len(marks) == 1
    assert len(_rows(db)) == 1


def test_the_cli_numbers_the_report_when_it_is_given_an_engagement(tmp_path: Path):
    project = _two_files(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    out = tmp_path / "cli-out"

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "blackbox",
            str(project),
            "--out",
            str(out),
            "--engagement",
            "acme",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "BLACKBOX_HOME": str(home)},
        capture_output=True,
        text=True,
        timeout=180,
    )

    assert completed.returncode == 0, completed.stderr
    assert "Redaction marks: [acme]" in completed.stdout
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["redaction"]["scheme"] == SCHEME
    assert "[REDACTED-1]" in json.dumps(report)
