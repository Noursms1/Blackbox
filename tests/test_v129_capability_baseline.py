"""The capability baseline holds the limits it states.

`docs/CAPABILITY-BASELINE.md` is the document every future addition is measured
against. This file is what makes it a baseline rather than a page: the matrix has
to stay complete, a state word cannot drift, evidence has to name something that
exists, the recorder and calibration rows have to agree with the documents and
fixtures that prove them, the four states have to be the code's own, and no
sentence in the file may state a claim the row does not support.

The point of each check is the failure it prevents:

- a row added without limits, which is how a capability quietly becomes a claim;
- a state word weakened or strengthened by editing one cell;
- evidence that points at a test nobody wrote;
- an external citation that loses its commit, so the number can no longer be
  traced to the run that produced it;
- a language or a corpus claim that moves while the code stays where it is;
- prose that says more than the row beside it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from blackbox.trace import STATES

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "CAPABILITY-BASELINE.md"
INSTRUMENTATION = ROOT / "docs" / "INSTRUMENTATION.md"
MANIFEST = ROOT / "tests" / "fixtures" / "calibration" / "manifest.json"

START = "<!-- capability-matrix:start -->"
END = "<!-- capability-matrix:end -->"

CAPABILITIES = [
    "Secret Detection",
    "Ownership / Call Graph",
    "Runtime Evidence / Recorder",
    "Compare",
    "Calibration",
    "Contained execution (synthetic workloads)",
    "VB6 identity adapter",
]

STATES_IN_DOC = {"available", "python only", "re-scan only", "blocked"}

# A claim is allowed only inside a sentence that negates it. Anything else is the
# product saying more than it has proven.
BINDING_SENTENCE = (
    "The hunting methodology and control gates prevented invalid comparisons and preserved "
    "UNDETERMINED as a distinct state. BLACKBOX was not invoked because no valid divergence "
    "survived interpretation and reached impact analysis."
)

BANNED = [
    "hunts bounty vulnerabilities",
    "finds vulnerabilities",
    "vulnerability discovery",
    "general accuracy",
    "all secret types",
    "all languages",
    "proves non-execution",
    "proves that the line did not run",
    "production-ready",
    "guaranteed",
    "complete coverage",
    # The 429 case: the gate stopped it, not BLACKBOX.
    "blackbox prevented",
    "blackbox stopped",
]
# The one row in the matrix the owner dictated in Arabic (28 December 2026). It is
# pinned here because the guard below makes an exception for it: that exception is
# sound only while the row carries his text, so if the row is removed, reworded or
# translated, the pin fails and the exception goes with it rather than outliving it.
OWNER_ARABIC_ROW_NAME = "VB6 identity adapter"
OWNER_ARABIC_ROW_TEXT = (
    "بيقرا سطور مراجع .vbp وبيطلع تبعياتها وأثرها.",
    "متختبرش على شجرة VB6 حقيقية: الشجرة الوحيدة اللي اشتغل عليها عينة مصنوعة، "
    "والعينة المصنوعة مش بديل عن شجرة حقيقية. قراءات دمج الـProgID وقاعدة "
    "beside-the-project والـsetup payload والـregistry اشتغلت على مدخلات مصنوعة بس.",
)

BANNED_WORD = re.compile(r"\bsecure\b")
NEGATIONS = ["not", "never", "no ", "cannot", "can not", "without", "n't", "nor", "nothing"]


def _text() -> str:
    assert DOC.exists(), "docs/CAPABILITY-BASELINE.md is missing"
    return DOC.read_text(encoding="utf-8")


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _matrix() -> list[list[str]]:
    text = _text()
    assert START in text and END in text, "the matrix markers are missing"
    block = text.split(START, 1)[1].split(END, 1)[0]
    rows = [_cells(line) for line in block.splitlines() if line.strip().startswith("|")]
    assert len(rows) >= 3, "the matrix has no rows"
    return rows[2:]  # header and separator


def _flat() -> str:
    """The document with its line wrapping removed, so a pinned sentence is
    checked as a sentence rather than as a line break."""
    # A quoted sentence is one sentence: the blockquote markers go before the
    # line wrapping is collapsed, so a pinned sentence is checked as written.
    text = re.sub(r"(?m)^>\s?", "", _text())
    return re.sub(r"\s+", " ", text)


def _sentences() -> list[str]:
    text = _text()
    parts = re.split(r"(?<=\.)\s+|\n", text)
    return [part.strip() for part in parts if part.strip()]


def _instrumentation_proven() -> set[str]:
    proven: set[str] = set()
    for line in INSTRUMENTATION.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) != 3 or cells[0].startswith("---") or cells[0] == "Language (as detected)":
            continue
        status = cells[2].lower()
        if "proven" in status and "not proven" not in status:
            proven.add(cells[0].replace("*", "").replace("`", "").strip())
    return proven


def test_the_matrix_names_his_five_capabilities_in_his_order():
    assert [row[0] for row in _matrix()] == CAPABILITIES


def test_every_row_is_complete_and_carries_its_limit():
    for row in _matrix():
        assert len(row) == 6, f"{row[0]}: expected 6 columns, got {len(row)}"
        for index, cell in enumerate(row):
            assert cell, f"{row[0]}: column {index} is empty"
        assert row[1] in STATES_IN_DOC, f"{row[0]}: state {row[1]!r} is not a state word"
        assert len(row[3].split()) >= 3, f"{row[0]}: the limit is not stated"
        assert len(row[5].split()) >= 3, f"{row[0]}: no next step"


def test_evidence_names_a_test_that_exists_or_an_external_commit():
    external = re.compile(r"external:[^@\s]+@[0-9a-f]{7,40}:[^\s]+")
    for row in _matrix():
        cell = row[4]
        tests = re.findall(r"tests/[A-Za-z0-9_/]+\.py", cell)
        if "external:" in cell:
            assert external.search(cell), f"{row[0]}: external evidence has no repo@commit:path"
            assert "not verified from this repository" in cell, (
                f"{row[0]}: external evidence does not say it was not verified here"
            )
        assert tests or "external:" in cell, f"{row[0]}: evidence names nothing"
        for path in tests:
            assert (ROOT / path).exists(), f"{row[0]}: {path} does not exist"


def test_the_recorder_row_agrees_with_the_instrumentation_document():
    proven = _instrumentation_proven()
    assert proven == {"Python"}, f"the instrumentation document proves {sorted(proven)}"
    row = next(row for row in _matrix() if row[0] == "Runtime Evidence / Recorder")
    assert row[1] == "python only"
    assert "Python" in " ".join(row)
    for language in ("Java", "JavaScript", "TypeScript", "PHP", "C#", "VB6"):
        assert language not in row[2] + row[1], f"the recorder row claims {language}"


def test_the_call_graph_row_names_exactly_the_languages_the_layer_reads():
    from blackbox.callgraph import LANGUAGES

    row = next(row for row in _matrix() if row[0] == "Ownership / Call Graph")
    assert row[1] == "available"
    for language, parser in LANGUAGES:
        assert language in row[2], f"the row does not name {language}"
        assert parser in row[2], f"the row does not name the parser for {language}"
    # Any language named in the row must be one the layer reads. The universe is
    # the languages the engine knows; a row that names another one fails here.
    claimed = {language for language, _ in LANGUAGES}
    for other in ("Python", "Ruby", "Go", "Java", "JavaScript", "TypeScript", "PHP", "C#", "VB6"):
        if re.search(rf"\b{re.escape(other)}\b", row[1] + " " + row[2]):
            assert other in claimed, f"the row claims {other}, which the layer does not read"


def test_the_calibration_row_agrees_with_the_only_corpus():
    kind = json.loads(MANIFEST.read_text(encoding="utf-8"))["kind"]
    assert kind == "synthetic", f"the corpus is now {kind!r}; the row must be re-measured"
    row = next(row for row in _matrix() if row[0] == "Calibration")
    assert row[1] == "blocked"
    assert "synthetic" in " ".join(row)
    assert "not calibrated" in _text().lower()


def test_the_four_states_are_the_code_s_own_and_are_not_synonyms():
    text = _text()
    for state in STATES:
        assert state in text, f"{state} is missing from the baseline"
    listed = []
    for line in text.splitlines():
        if line.strip().startswith("| `OBSERVED") or line.strip().startswith("| `NOT_OBSERVED") or line.strip().startswith("| `INSUFFICIENT"):
            listed.append(_cells(line)[0].strip("`"))
    assert listed == list(STATES), f"the state table lists {listed}"
    flat = _flat().lower()
    assert "not synonyms" in flat
    assert "absence of evidence is not evidence of absence" in flat


def test_the_conclusion_and_the_engineering_decision_are_his_words():
    flat = _flat()
    assert "BLACKBOX today is not an engine that hunts bounty vulnerabilities independently." in flat
    assert "It is an assistant in specific parts of the research cycle" in flat
    assert (
        "Programs that provide no repository in scope still need behavioural testing "
        "and manual review within the program's rules."
    ) in flat
    assert "No claim goes wider than its row." in flat
    assert "Calibration stays closed until enough real runtime data exists." in flat
    assert "The success of an analysis tool is not the success of finding a vulnerability." in flat
    assert "A row without evidence is not proven" in flat


def test_the_responsibility_split_is_his_and_the_binding_sentence_is_verbatim():
    flat = _flat()

    # The split, in his words.
    assert "The hunting methodology decides what is worth analysing." in flat
    assert (
        "The control gate enforces whether a comparison is valid enough to move to the next stage."
    ) in flat
    assert (
        "BLACKBOX analyses the impact of what reached it, and it does not grant legitimacy "
        "to a result that preceded its analysis."
    ) in flat

    # The binding sentence, verbatim, once.
    assert flat.count(BINDING_SENTENCE) == 1, "the binding sentence is missing or altered"

    # English only: no translation of it anywhere in this file. The one exception
    # is the VB6 identity adapter row, which the owner dictated in Arabic on
    # 28 December 2026 and whose wording is not this file's to translate; that row
    # is removed before the scan rather than the scan being dropped, so every other
    # line stays under the check. The exception is conditional: it holds only while
    # the row carries his text, and
    # test_the_arabic_exception_is_held_by_the_row_it_was_written_for fails if the
    # row is removed, reworded or translated.
    body = "\n".join(
        line
        for line in _text().splitlines()
        if not line.startswith("| VB6 identity adapter |")
    )
    assert not any("\u0600" <= character <= "\u06ff" for character in body)

    # The prohibition it carries.
    assert "We do not say that BLACKBOX prevented a 429 from becoming a finding." in flat


def test_the_arabic_exception_is_held_by_the_row_it_was_written_for():
    """The guard above scans the file with one row removed.

    That exception is sound only while the row is the owner's own text. This pins the
    row's name and both of his sentences, so removing the row, rewording it, or
    translating it fails here instead of leaving the exception behind with nothing to
    justify it.
    """

    rows = [row for row in _matrix() if row[0] == OWNER_ARABIC_ROW_NAME]
    assert len(rows) == 1, (
        f"the owner's Arabic row {OWNER_ARABIC_ROW_NAME!r} is missing or duplicated; "
        "the Arabic exception in the guard above must go with it"
    )
    row = rows[0]
    assert row[2] == OWNER_ARABIC_ROW_TEXT[0], (
        "the first sentence of the owner's row was reworded or translated; his text is "
        "not this file's to edit"
    )
    assert row[3] == OWNER_ARABIC_ROW_TEXT[1], (
        "the limit in the owner's row was reworded or translated; his text is not this "
        "file's to edit"
    )


def test_no_sentence_states_a_banned_claim_without_negating_it():
    for sentence in _sentences():
        low = sentence.lower()
        for phrase in BANNED:
            if phrase in low:
                assert any(negation in low for negation in NEGATIONS), (
                    f"unqualified claim {phrase!r}: {sentence}"
                )
        if BANNED_WORD.search(low):
            assert any(negation in low for negation in NEGATIONS), (
                f"unqualified claim 'secure': {sentence}"
            )


def test_the_one_measured_number_stays_inside_its_row():
    text = _text()
    assert text.count("7,034") == 1, "the secret-detection number is stated more than once"
    block = text.split(START, 1)[1].split(END, 1)[0]
    assert "7,034" in block, "the number left the matrix row that owns it"
