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


# --- what the count is of -----------------------------------------------------

MIXED = {
    "engine/guard.py": 'def f(t):\n    raise ApiDenied("out_of_scope", "Target is out of scope for this program.", 403)\n',
    "engine/scope.py": 'def g(t):\n    raise InvalidTarget("empty target")\n',
    "data/scripts/tool.py": 'def h(x):\n    raise ValueError("the scan needs a target to run against")\n',
    "tests/test_thing.py": 'def i():\n    raise RuntimeError("the fixture is not there")\n',
}


def test_a_tool_scripts_string_is_not_counted_as_a_refusal():
    report = analyse_refusals(MIXED, {path: "Python" for path in MIXED})
    row = next(r for r in report["rows"] if r["file"].startswith("data/"))

    assert row["counted_as_a_refusal"] is False
    assert "tool script" in row["not_counted_because"]


def test_a_test_fixtures_string_is_not_counted():
    report = analyse_refusals(MIXED, {path: "Python" for path in MIXED})
    row = next(r for r in report["rows"] if r["file"].startswith("tests/"))

    assert row["counted_as_a_refusal"] is False
    assert "test fixture" in row["not_counted_because"]


def test_an_argument_validation_is_not_counted():
    report = analyse_refusals(MIXED, {path: "Python" for path in MIXED})
    row = next(r for r in report["rows"] if r["sentence"] == "empty target")

    assert row["counted_as_a_refusal"] is False
    assert "argument validation" in row["not_counted_because"]


def test_an_engine_refusal_is_counted():
    report = analyse_refusals(MIXED, {path: "Python" for path in MIXED})
    row = next(r for r in report["rows"] if r["sentence"].startswith("Target is out of scope"))

    assert row["counted_as_a_refusal"] is True
    assert row["not_counted_because"] is None


def test_the_old_number_is_kept_beside_the_new_one():
    report = analyse_refusals(MIXED, {path: "Python" for path in MIXED})
    stats = report["stats"]

    assert stats["sentences"] == 4
    assert stats["counted_refusals"] == 1
    assert stats["not_counted"] == 3
    assert stats["counted_refusals"] + stats["not_counted"] == stats["sentences"]
    assert stats["counted_naming_a_party"] == 1
    assert stats["counted_not_naming_a_party"] == 0


def test_a_sentence_in_a_new_kind_of_file_is_counted_by_default():
    """The rule excludes three named kinds. A fourth kind must be added on purpose.

    If an unknown directory or an unknown exception type were quietly excluded,
    the count could shrink again without anyone deciding to shrink it.
    """
    tree = {
        "engine/new_place.py": 'def f(t):\n    raise SomeNewError("a refusal nobody classified yet")\n',
        "vendor/other.py": 'def g(t):\n    raise AnotherError("another sentence nobody classified")\n',
    }
    report = analyse_refusals(tree, {path: "Python" for path in tree})

    assert [row["counted_as_a_refusal"] for row in report["rows"]] == [True, True]
    assert all(row["not_counted_because"] is None for row in report["rows"])
