"""The reader reports the party a raise site supplies, apart from the sentence's words.

A refusal type that cannot be constructed without a party makes the raiser say
which party refused. That is a fact about the code; whether the sentence's own
words name a party is a different fact, and the two are counted separately so
neither is read as the other.
"""

from __future__ import annotations

from blackbox.refusals import analyse_refusals

TREE = {
    "engine/guard.py": '''
PROGRAM_SCOPE = "program_scope"

def check(target):
    if not target:
        raise ScopeDenied("empty_target", "The target is empty, so nothing was checked.",
                          party=PROGRAM_SCOPE)

def other(target):
    raise ScopeDenied("out_of_scope", "Target is explicitly out of scope for this program.")
''',
}


def test_a_party_the_raiser_supplies_is_reported_and_named():
    report = analyse_refusals(TREE, {path: "Python" for path in TREE})
    row = next(r for r in report["rows"] if r["sentence"].startswith("The target is empty"))

    assert row["party_supplied_by_raiser"] is True
    assert row["party_supplied"] == "program_scope"
    # The sentence's own words still name no party, and that count is unchanged.
    assert row["names_a_party"] is False


def test_a_raise_without_a_party_is_reported_as_supplying_none():
    report = analyse_refusals(TREE, {path: "Python" for path in TREE})
    row = next(r for r in report["rows"] if r["sentence"].startswith("Target is explicitly out"))

    assert row["party_supplied_by_raiser"] is False
    assert row["party_supplied"] is None


def test_the_summary_counts_the_supplied_parties_separately_from_the_words():
    report = analyse_refusals(TREE, {path: "Python" for path in TREE})

    assert report["stats"]["party_supplied_by_the_raiser"] == 1
    assert report["stats"]["naming_a_party"] == 1  # the second sentence names the program in its words
