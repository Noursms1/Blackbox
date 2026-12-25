"""A claim about the tree, answered by a program instead of by memory.

Three claims in this repository were wrong in one night, and each was wrong because a
person checked it by hand: a licence sentence that wraps across a line break (a
literal grep found nothing and was read as corrected), a ledger that said seven done
while two more were finished, and a count typed beside a table. `scripts/check_claim.py`
answers one claim per invocation - a sha, a path at a sha, a line, a piece of text, a
count - and exits non-zero when the claim is not found.

The tests run it as a program, against a tree built here, because the interface is what
a caller uses: the exit status is the answer.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_claim.py"


def _run(*args: str) -> tuple[int, str]:
    result = subprocess.run([sys.executable, str(SCRIPT), *args],
                            capture_output=True, text=True, cwd=ROOT)
    return result.returncode, (result.stdout + result.stderr).strip()


def _tree(tmp_path: Path) -> Path:
    (tmp_path / "docs").mkdir(parents=True)
    (tmp_path / "docs" / "PAGE.md").write_text(
        "line one\nBoth belong to the third-party notice, which does\nnot exist yet.\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_one():\n    pass\n", encoding="utf-8")
    (tmp_path / "tests" / "test_b.py").write_text(
        "def test_two():\n    pass\n\ndef test_three():\n    pass\n", encoding="utf-8"
    )
    return tmp_path


def test_a_commit_that_exists_is_true():
    code, out = _run("--sha", "8bca9d5")
    assert code == 0, out
    assert out.startswith("true")


def test_a_commit_that_does_not_exist_is_not_found():
    code, out = _run("--sha", "deadbeef")
    assert code == 1, out
    assert out.startswith("not found")


def test_a_line_answers_with_its_text(tmp_path: Path):
    tree = _tree(tmp_path)
    code, out = _run("--root", str(tree), "--path", "docs/PAGE.md", "--line", "2")
    assert code == 0, out
    assert "Both belong to the third-party notice, which does" in out


def test_a_line_past_the_end_is_not_found(tmp_path: Path):
    tree = _tree(tmp_path)
    code, out = _run("--root", str(tree), "--path", "docs/PAGE.md", "--line", "99")
    assert code == 1, out


def test_a_wrapped_sentence_is_found_where_a_literal_search_misses_it(tmp_path: Path):
    """The failure that started this: the sentence wraps, so `grep` reports it absent."""

    tree = _tree(tmp_path)
    literal = (tree / "docs" / "PAGE.md").read_text(encoding="utf-8")
    assert "which does not exist yet" not in literal, "the fixture must wrap the sentence"

    code, out = _run("--root", str(tree), "--path", "docs/PAGE.md",
                     "--grep", "which does not exist yet")
    assert code == 0, out

    code, out = _run("--root", str(tree), "--path", "docs/PAGE.md",
                     "--grep", "which does not exist yet", "--literal")
    assert code == 1, "a literal search must still miss it, which is the point"


def test_a_count_over_a_directory_is_answered(tmp_path: Path):
    tree = _tree(tmp_path)
    code, out = _run("--root", str(tree), "--path", "tests", "--count", "def test_", "--expect", "3")
    assert code == 0, out
    assert "occurs 3 times" in out

    code, out = _run("--root", str(tree), "--path", "tests", "--count", "def test_", "--expect", "4")
    assert code == 1, out
    assert "occurs 3 times, the claim says 4" in out


def test_a_count_without_the_claimed_number_is_refused(tmp_path: Path):
    tree = _tree(tmp_path)
    code, out = _run("--root", str(tree), "--path", "tests", "--count", "def test_")
    assert code != 0
    assert "--expect" in out


def test_the_repositorys_own_claims_can_be_checked_with_it():
    """Two real claims from the tree, checked the way a reader would."""

    code, out = _run("--path", "LICENSE", "--grep", "THIRD_PARTY-NOTICES.md")
    assert code == 0, out
    code, out = _run("--path", "LICENSE", "--grep", "which does not exist yet")
    assert code == 1, out
