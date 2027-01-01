# -*- coding: utf-8 -*-
"""A page that cites evidence has to cite evidence that exists.

Three levels of check on `GATES.md` and the README's progress log, in the order
they catch things:

1. no landing marker was published instead of a sha - `test_v159_no_landing_tokens.py`;
2. every sha the page cites exists in this repository's history;
3. where the page says `path @ sha`, that path exists in that commit.

Level 2 catches a typed sha that was never a commit. Level 3 catches the subtler
failure: a real sha that does not contain the file it is cited for, which reads as
evidence and is not.

The fourth check here is the one the owner asked for after finding two counts that
were off by one in the same direction: every count in the prose is counted from the
table it describes, so the page cannot disagree with itself. A number typed by hand
is the defect; a number derived from the rows is the fix.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "GATES.md"
README = ROOT / "README.md"

#: Commits of other repositories, cited as corpus identities. They are not in this
#: repository's history and never will be; each is named with what it identifies so
#: an addition here is a deliberate act rather than a widening of the rule.
EXTERNAL_CORPUS = {
    "52fa3ae": "JamesNK/Newtonsoft.Json, the C# measurement tree",
    "2f2627d": "App-vNext/Polly, the second C# measurement tree",
    "ada4875": "alexandria-plsql-utils, the PL/SQL discovery tree",
    "11b81f1": "utPLSQL, the second PL/SQL measurement tree",
    "f46e2ad": "PhotoDemon, the VB6 discovery tree",
    "2283bfd": "staxrip, the VB.NET discovery tree",
    "59cc6c2": "AWS CardDemo, the COBOL discovery tree",
    "8da890e": "Inno Setup, the Delphi discovery tree",
}

SHA = re.compile(r"\b([0-9a-f]{7,40})\b")


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def _cites() -> list[tuple[str, str]]:
    """Every (file, sha) the two documents cite."""
    found = []
    for path in (PAGE, README):
        text = path.read_text(encoding="utf-8")
        for sha in SHA.findall(text):
            if sha in EXTERNAL_CORPUS:
                continue
            found.append((path.name, sha))
    return found


def test_every_cited_sha_exists_in_this_repository():
    missing = []
    for name, sha in _cites():
        completed = _git("cat-file", "-e", "%s^{commit}" % sha)
        if completed.returncode != 0:
            missing.append("%s: %s" % (name, sha))
    assert not missing, "shas cited that are not commits here: " + "; ".join(sorted(set(missing)))


def test_every_path_cited_at_a_sha_exists_in_that_commit():
    """`path @ sha` has to be true of that commit, not only of HEAD."""
    pattern = re.compile(r"`([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)`\s*@\s*`([0-9a-f]{7,40})`")
    broken = []
    for path in (PAGE, README):
        for target, sha in pattern.findall(path.read_text(encoding="utf-8")):
            completed = _git("cat-file", "-e", "%s:%s" % (sha, target))
            if completed.returncode != 0:
                broken.append("%s: %s @ %s" % (path.name, target, sha))
    assert not broken, (
        "a path is cited at a commit that does not contain it: " + "; ".join(broken)
    )


def _rows(text: str, heading: str) -> list[list[str]]:
    """The rows of the first table under a heading, as cell lists."""
    start = text.index(heading)
    lines = text[start:].splitlines()
    rows = []
    started = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|"):
            started = True
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            rows.append(cells)
        elif started:
            break
    return rows[1:]  # drop the header row


def test_the_gate_count_in_the_prose_is_counted_from_the_table():
    text = PAGE.read_text(encoding="utf-8")
    rows = _rows(text, "## The page")
    assert len(rows) == 10, "the gate table is not ten rows: %d" % len(rows)
    without_evidence = [row for row in rows if row[2].strip().lower() == "none"]
    said = re.search(r"(\w+) of the ten gates have no evidence at all", text)
    assert said, "the prose no longer states the count this test holds"
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10}
    claimed = words.get(said.group(1).lower())
    assert claimed == len(without_evidence), (
        "the prose says %s gates have no evidence and the table has %d"
        % (said.group(1), len(without_evidence))
    )


def test_the_slice_count_in_the_prose_is_counted_from_the_table():
    text = PAGE.read_text(encoding="utf-8")
    rows = _rows(text, "## Gate 4 — Egyptian market legacy")
    slices = [row for row in rows if row[0].startswith("`G4-")]
    assert slices, "the slice table was not found"
    unmeasured = [row for row in slices if "measured" not in row[2].lower()]
    said = re.search(r"(\w+) of eleven slices have no exit proof", text)
    assert said, "the prose no longer states the count this test holds"
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10}
    claimed = words.get(said.group(1).lower())
    assert claimed == len(unmeasured), (
        "the prose says %s slices have no exit proof and the table has %d unmeasured"
        % (said.group(1), len(unmeasured))
    )


def test_the_readme_gate_count_is_counted_from_the_gates_table():
    """The README's count and GATES.md's table are the same number or one of them is wrong.

    The README said six while the table showed seven, and nothing noticed because the
    README's number was typed. It is now held to the table, so the two cannot drift.
    """
    page = PAGE.read_text(encoding="utf-8")
    rows = _rows(page, "## The page")
    without_evidence = [row for row in rows if row[2].strip().lower() == "none"]
    said = re.search(r"(\w+) of the ten have no evidence yet", README.read_text(encoding="utf-8"))
    assert said, "the README no longer states the count this test holds"
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10}
    claimed = words.get(said.group(1).lower())
    assert claimed == len(without_evidence), (
        "the README says %s gates have no evidence and GATES.md's table has %d"
        % (said.group(1), len(without_evidence))
    )


def test_the_programme_sentence_is_counted_from_its_ledger():
    """The programme's own sentence is held to its own table, as GATES.md's is.

    The document declares a typed number beside a countable table a defect, and then
    carried one: it said six done and four open while its ledger showed seven and
    three. The fix is not the number, it is this derivation - the sentence now says
    what the table says, or this fails.
    """
    programme = (ROOT / "docs" / "PROGRAMME.md").read_text(encoding="utf-8")
    start = programme.index("## 2. Where the tree stands")
    ledger = programme[start:programme.index("\n## ", start + 1)]
    rows = [line for line in ledger.splitlines() if re.match(r"^\| \d+ \|", line)]
    assert len(rows) == 10, "the ledger is not ten rows: %d" % len(rows)
    states = [cell.strip() for cell in (row.split("|")[3] for row in rows)]
    done = [state for state in states if state == "done"]
    open_items = [state for state in states if state != "done"]

    said = re.search(
        r"(\w+) of the ten are done at `[0-9a-f]{7,40}` and (\w+) (?:are|is) open", programme
    )
    assert said, "the programme no longer states the count this test holds"
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10}
    assert words.get(said.group(1).lower()) == len(done), (
        "the sentence says %s done and the ledger has %d" % (said.group(1), len(done)))
    assert words.get(said.group(2).lower()) == len(open_items), (
        "the sentence says %s open and the ledger has %d" % (said.group(2), len(open_items)))


PROGRAMME = ROOT / "docs" / "PROGRAMME.md"


def test_the_programme_names_one_tree() -> None:
    """Every item's state names the tree the ledger's heading names, and it is a commit.

    The document was written against one tree and landed against a later one, and the
    per-item states kept the older sha while the ledger named the newer. Three of them
    were then false of the tree the document said it stood at: the README's count was
    corrected, the count narration was corrected, and the D1 second half was in the
    tree while the item said it was absent. One tree, named once, is what stops that.
    """
    text = PROGRAMME.read_text(encoding="utf-8")
    heading = re.search(r"Where the tree stands at `([0-9a-f]{7,40})`", text)
    assert heading, "the ledger heading no longer names the tree it was read at"
    named = heading.group(1)
    states = set(re.findall(r"State at `([0-9a-f]{7,40})`", text))
    assert states == {named}, (
        "the per-item states name %s and the ledger names %s" % (sorted(states), named)
    )
    assert _git("cat-file", "-e", named + "^{commit}").returncode == 0, (
        "%s is not a commit in this repository" % named
    )


def test_every_done_ledger_row_cites_a_commit_that_shows_its_evidence() -> None:
    """A row may say done only with a commit that exists and shows the work it names.

    The ledger said seven done while two of its rows had been finished for hours, and
    nothing noticed because a state word is not checked against anything. So each done
    row is read here: it must cite a commit, every commit it cites must exist, and when
    the row names a file as its evidence at least one of its commits must touch that
    file. That is the check that would have caught the lag before a reader did.
    """
    programme = (ROOT / "docs" / "PROGRAMME.md").read_text(encoding="utf-8")
    start = programme.index("## 2. Where the tree stands")
    ledger = programme[start:programme.index("\n## ", start + 1)]
    rows = [line for line in ledger.splitlines() if re.match(r"^\| \d+ \|", line)]
    assert len(rows) == 10, "the ledger is not ten rows: %d" % len(rows)

    problems: list[str] = []
    for line in rows:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        number, state, evidence = cells[0], cells[2], cells[3]
        if state != "done":
            continue
        cited = re.findall(r"\b[0-9a-f]{7,40}\b", evidence)
        if not cited:
            problems.append(f"row {number}: done with no commit in its evidence")
            continue
        # A path the row names as its evidence, with any :line suffix removed. A bare
        # module name or a phrase in backticks is not a path and is not checked.
        suffix = (".py", ".md", ".toml", ".json", ".yml", ".yaml", ".txt", ".cfg", ".sql")
        named = [
            token.split(":")[0]
            for token in re.findall(r"`([^`]+)`", evidence)
            if not token.startswith("-")
            and (
                "/" in token.split(":")[0]
                or token.split(":")[0].lower().endswith(suffix)
            )
        ]
        touches = False
        for sha in cited:
            if _git("cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
                problems.append(f"row {number}: {sha} is not a commit in this repository")
                continue
            changed = _git("show", "--name-only", "--format=", sha).stdout
            if not named or any(path in changed for path in named):
                touches = True
        if named and not touches:
            problems.append(
                "row %s: no cited commit touches %s" % (number, ", ".join(sorted(set(named))))
            )
    assert not problems, "; ".join(problems)


def _programme_items() -> list[str]:
    """Every `### ` item in the programme, as its own block of text."""
    text = PROGRAMME.read_text(encoding="utf-8")
    return re.split(r"(?m)^### ", text)[1:]


def _item_state(block: str) -> str | None:
    """The state an item's own state line names, normalised, or None if it has none."""
    match = re.search(r"State at `034cdfe`[^\n]*", block)
    if not match:
        return None
    rest = re.sub(r"^State at `034cdfe`[^.]*\.?\*{0,2}", "", match.group(0)).strip().lower()
    for key in ("deferred", "blocked", "in flight", "not started", "partial", "done"):
        if rest.startswith(key):
            return key
    return "recorded in prose"


def test_the_programme_counts_every_state_including_deferred() -> None:
    """Deferred is a state of its own, and the table is derived from the items.

    The owner's ruling of 31 December 2026 added `deferred` to the vocabulary: an item
    accepted into the plan and deliberately inactive, with entry conditions recorded -
    not `blocked`, because no external obstacle stands on it, and not `not started`,
    because that word does not separate an item nobody decided about from one decided
    and deferred. It counts in the denominator as its own state, so the totals
    reconcile without it being counted active or done.
    """
    counts: dict[str, int] = {}
    for block in _programme_items():
        state = _item_state(block)
        if state is None:
            continue
        counts[state] = counts.get(state, 0) + 1

    text = PROGRAMME.read_text(encoding="utf-8")
    start = text.index("## 14. The states, counted")
    table = text[start:]
    rows = dict(
        (label.strip(), int(number))
        for label, number in re.findall(r"^\| ([^|*]+?) \| (\d+) \|$", table, flags=re.M)
    )
    labels = {
        "done": "done",
        "partial": "partial",
        "not started": "not started",
        "in flight": "in flight",
        "blocked": "blocked",
        "deferred": "deferred",
        "recorded in prose, not in the vocabulary": "recorded in prose",
    }
    for label, state in labels.items():
        assert rows.get(label) == counts.get(state, 0), (
            "the table says %r for %s and the items say %d"
            % (rows.get(label), state, counts.get(state, 0))
        )
    total = int(re.search(r"\*\*total items with a state line\*\* \| \*\*(\d+)\*\*", table).group(1))
    assert total == sum(counts.values()), (
        "the table's total is %d and the items count %d" % (total, sum(counts.values()))
    )
    assert rows["deferred"] + sum(v for k, v in counts.items() if k != "deferred") == total


def test_a_deferred_item_carries_its_reason_entry_conditions_predecessors_and_claim() -> None:
    """The label is not enough: a deferred item must carry what deferring it costs.

    Missing any of the four is what makes "deferred" a place to put work rather than a
    decision, so each one is required to be present and non-empty.
    """
    deferred = [b for b in _programme_items() if _item_state(b) == "deferred"]
    assert deferred, "no item carries the deferred state; the ruling named one"
    assert [b.split("\n", 1)[0].strip() for b in deferred] == ["1. Base/head drift"], (
        "an item took the deferred state without an explicit decision: %s"
        % [b.split("\n", 1)[0].strip() for b in deferred]
    )
    for block in deferred:
        for label in ("Why deferred", "Entry conditions", "Predecessors", "Claim while deferred"):
            match = re.search(r"\*\*%s\.\*\* (.+)" % re.escape(label), block)
            assert match, "a deferred item has no %s field" % label
            assert len(match.group(1).strip()) > 20, "%s is empty" % label
