"""Which refusals a run records, and whether each names the party that refused."""

from __future__ import annotations

import json
from pathlib import Path

from blackbox.refusals import analyse_refusals

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "refusals"


def _texts() -> tuple[dict[str, str], dict[str, str]]:
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in sorted(FIXTURE.rglob("*.py")):
        relative = path.relative_to(FIXTURE).as_posix()
        texts[relative] = path.read_text(encoding="utf-8")
        languages[relative] = "Python"
    return texts, languages


def _section() -> dict:
    texts, languages = _texts()
    return analyse_refusals(
        texts,
        languages,
        guard_modules=("engine.net_guard",),
        scope_modules=("engine.scope",),
    )


def test_a_guard_refusal_is_attributed_to_the_guard_and_says_so():
    section = _section()
    guard = [row for row in section["rows"] if row["party"] == "the application's guard"]
    assert guard, section["rows"]
    assert all(row["names_a_party"] for row in guard)
    assert any("run scope" in row["sentence"] for row in guard)


def test_a_scope_refusal_that_names_no_party_is_reported_that_way():
    section = _section()
    scope = [row for row in section["rows"] if row["party"] == "the program's scope"]
    assert scope, section["rows"]
    assert any(not row["names_a_party"] for row in scope), scope


def test_the_same_sentence_from_two_places_is_named_as_shared():
    section = _section()
    shared = section["shared_sentences"]
    assert "The upload carried no bytes." in shared, shared
    assert sorted(shared["The upload carried no bytes."]) == ["app", "engine.artefacts"]


def test_a_reason_code_is_not_reported_as_a_sentence():
    section = _section()
    texts, languages = _texts()
    texts["extra.py"] = 'def f():\n    return {"reason": "scope_denied"}\n'
    languages["extra.py"] = "Python"
    again = analyse_refusals(texts, languages)
    assert not any(row["sentence"] == "scope_denied" for row in again["rows"])


def test_the_counts_add_up_and_the_limits_are_stated():
    section = _section()
    stats = section["stats"]
    assert stats["naming_a_party"] + stats["not_naming_a_party"] == stats["sentences"]
    limits = " ".join(section["limits"])
    assert "assembled at run time" in limits
    assert "read from its words" in limits


def test_the_answer_is_deterministic():
    first = _section()
    second = _section()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
