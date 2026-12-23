"""Whether a recorded value is ever read, and by whom."""

from __future__ import annotations

import json
from pathlib import Path

from blackbox.consumption import analyse_consumption

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "consume"


def _texts() -> tuple[dict[str, str], dict[str, str]]:
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in sorted(FIXTURE.rglob("*.py")):
        relative = path.relative_to(FIXTURE).as_posix()
        texts[relative] = path.read_text(encoding="utf-8")
        languages[relative] = "Python"
    return texts, languages


def _section(key: str = "suppressed") -> dict:
    texts, languages = _texts()
    return analyse_consumption(texts, languages, key)


def test_a_key_read_only_by_a_test_is_not_called_consumed():
    section = _section()
    assert section["verdict"] == "recorded, read only by tests"
    assert section["stats"]["readers_outside_tests"] == 0
    assert section["stats"]["readers_in_tests"] >= 1


def test_the_writers_are_named_with_their_functions():
    section = _section()
    writers = {(row["file"], row["line"], row["function"]) for row in section["producers"]}
    assert ("engine/filter.py", 2, "engine.filter.decide") in writers, writers


def test_a_key_no_code_reads_is_reported_as_not_consumed():
    section = _section("nobody_reads_this")
    assert section["verdict"] == "recorded and not consumed"
    assert section["stats"]["traced_readers"] == 0


def test_a_reader_outside_tests_makes_it_consumed():
    texts, languages = _texts()
    texts["app2.py"] = (
        "from engine import filter as class_filter\n\n\n"
        "def run(tool_id):\n"
        "    decision = class_filter.decide(tool_id)\n"
        "    return decision['suppressed']\n"
    )
    languages["app2.py"] = "Python"
    section = analyse_consumption(texts, languages, "suppressed")
    assert section["verdict"] == "consumed"
    assert section["stats"]["readers_outside_tests"] >= 1


def test_the_section_states_its_one_hop_limit():
    limits = " ".join(_section()["limits"])
    assert "One hop" in limits
    assert "not followed" in limits


def test_the_answer_is_deterministic():
    assert json.dumps(_section(), sort_keys=True) == json.dumps(_section(), sort_keys=True)
