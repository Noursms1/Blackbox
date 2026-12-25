"""LICENSE names the third-party notice, and cannot go back to denying it exists.

Two sentences in `LICENSE` said the third-party notice did not exist yet: one in
section 2 and one closing section 13. `THIRD_PARTY-NOTICES.md` was then written and
landed, so both sentences were false while the tree said the opposite.

The reason they survived a check is the reason these tests normalise whitespace
first. The sentence wraps across a line break in the file:

    Both belong to the third-party notice, which does
    not exist yet.

A literal `grep -F 'which does not exist yet'` matches nothing on that text and was
read as "already corrected". Every assertion here runs on `_flat(text)`, which
collapses all whitespace to single spaces, so a sentence split at any column is
found, and `test_a_sentence_split_across_a_line_break_is_still_found` proves the
mechanism on a synthetic wrapped copy rather than trusting it.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LICENSE = ROOT / "LICENSE"
NOTICE = ROOT / "THIRD_PARTY-NOTICES.md"

NOTICE_NAME = "THIRD_PARTY-NOTICES.md"

# What LICENSE must say now, in the owner's own words, in both places.
SECTION_2 = (
    "What this list is, and what it is not. It is the dependency set the project "
    "declares. The complete third-party inventory \u2014 every component, the licence "
    "text of each, and any code copied or vendored into the repository \u2014 is "
    "`THIRD_PARTY-NOTICES.md` at the repository root, and is part of this notice for "
    "that purpose. Where this section and that document disagree about a component, "
    "that document's per-component entry governs."
)
SECTION_13 = (
    "A complete third-party notice \u2014 every component, its licence text, and any "
    "code vendored into the repository \u2014 is `THIRD_PARTY-NOTICES.md` at the "
    "repository root, and is part of this notice for that purpose."
)

# What LICENSE must no longer say. Matched on flattened text, never as a literal
# substring of the file, because both of these wrap across a line break.
OLD_SENTENCES = (
    "the third-party notice, which does not exist yet",
    "is a separate document and is still outstanding",
    "code copied or vendored into the repository has not been inventoried",
    "the licence text of each component is not reproduced here",
)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _license_text() -> str:
    assert LICENSE.is_file(), "LICENSE is missing from the repository root"
    return _flat(LICENSE.read_text(encoding="utf-8"))


def test_the_notice_document_exists() -> None:
    assert NOTICE.is_file(), (
        "%s is named by LICENSE and by the README, and it is not in the tree"
        % NOTICE_NAME
    )
    text = _flat(NOTICE.read_text(encoding="utf-8"))
    assert len(text) > 2000, "%s is present but carries no notice" % NOTICE_NAME
    assert "licen" in text.lower(), (
        "%s carries no licence text, so it is not the document LICENSE names"
        % NOTICE_NAME
    )


def test_license_names_the_notice_in_section_two() -> None:
    assert NOTICE_NAME in _license_text()
    assert SECTION_2 in _license_text(), (
        "section 2 of LICENSE no longer states what the notice is and that its "
        "per-component entry governs"
    )


def test_license_names_the_notice_in_section_thirteen() -> None:
    assert SECTION_13 in _license_text(), (
        "the closing sentence of section 13 of LICENSE no longer names %s"
        % NOTICE_NAME
    )


@pytest.mark.parametrize("sentence", OLD_SENTENCES)
def test_no_sentence_denies_the_notice_exists(sentence: str) -> None:
    assert sentence not in _license_text(), (
        "LICENSE still carries an absence that is now false: %r" % sentence
    )


def test_a_sentence_split_across_a_line_break_is_still_found() -> None:
    """The check must catch the wrapped form, which is the form that fooled a grep."""
    wrapped = "Both belong to the third-party notice, which does\nnot exist yet.\n"
    assert "which does not exist yet" not in wrapped
    assert "which does not exist yet" in _flat(wrapped)
