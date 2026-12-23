"""What the data-file key layer answers, held to a fixture small enough to check.

The fixture is a declaration file read the way a real project reads one: a path
built from a module constant, opened inside a `with`, parsed by `json.load`, and
then read key by key in a second function that receives the document as a
parameter. Each test names one link of that chain, so a failure says which link
broke rather than that the answer changed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox.datafiles import analyse_data_files

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "datakeys"
DECLARATIONS = "config/declarations.json"


def _texts() -> tuple[dict[str, str], dict[str, str]]:
    texts: dict[str, str] = {}
    languages: dict[str, str] = {}
    for path in sorted(FIXTURE.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(FIXTURE).as_posix()
        suffix = path.suffix.lower()
        language = {
            ".py": "Python",
            ".json": "JSON",
            ".yaml": "YAML",
            ".yml": "YAML",
            ".toml": "TOML",
        }.get(suffix)
        if language is None:
            continue
        texts[relative] = path.read_text(encoding="utf-8")
        languages[relative] = language
    return texts, languages


@pytest.fixture(scope="module")
def section() -> dict:
    texts, languages = _texts()
    return analyse_data_files(texts, languages, None)


def _readers(section: dict, data_file: str) -> dict[str, dict]:
    return {
        row["function"]: row
        for row in section["readers"]
        if row["data_file"] == data_file
    }


def test_the_declaration_file_is_found_with_the_keys_it_defines(section):
    record = next(item for item in section["files"] if item["path"] == DECLARATIONS)
    assert record["parser"] == "json"
    assert record["error"] is None
    keys = {row["key"] for row in record["keys"]}
    assert {"version", "prohibited_actions", "tools", "tools.alpha.output_classes"} <= keys
    assert {"shape": "tools.*.output_classes", "records": 2} in record["shapes"]


def test_the_file_is_found_through_a_module_constant_and_a_local_default(section):
    readers = _readers(section, DECLARATIONS)
    opens = readers["engine.filter.load_declarations"]["opens"]
    assert opens, "the open was not matched to the declaration file"
    assert {row["match"] for row in opens} == {"path"}
    assert {"config", "declarations.json"} == set(opens[0]["components"])


def test_the_loader_and_the_decider_are_the_readers(section):
    readers = _readers(section, DECLARATIONS)
    assert "engine.filter.load_declarations" in readers
    assert "engine.filter._decide" in readers
    keys = {row["key"] for row in readers["engine.filter._decide"]["keys"]}
    assert {"tools", "prohibited_actions", "action", "output_classes"} <= keys


def test_a_function_that_reads_another_object_is_not_called_a_reader(section):
    readers = _readers(section, DECLARATIONS)
    assert "engine.filter.unrelated" not in readers
    named = {row["function"]: row for row in section["not_readers"]}
    assert "engine.filter.unrelated" in named
    assert named["engine.filter.unrelated"]["reads"][0]["key"] == "class"
    assert named["engine.filter.unrelated"]["reads"][0]["document"] is None


def test_the_chain_reaches_the_route_that_starts_it(section):
    readers = _readers(section, DECLARATIONS)
    entries = readers["engine.filter._decide"]["entry_points"]
    assert entries, "no entry point was found for the decider"
    assert entries[0]["entry_point"] == "app.run"
    assert entries[0]["kind"] == "route"
    assert entries[0]["path"] == [
        "app.run",
        "app._for",
        "engine.filter.decide",
        "engine.filter._decide",
    ]


def test_a_read_inside_a_nested_definition_belongs_to_it_alone(section):
    readers = _readers(section, DECLARATIONS)
    assert "engine.filter.outer.inner" in readers
    outer_keys = {row["key"] for row in readers.get("engine.filter.outer", {}).get("keys", [])}
    assert "version" not in outer_keys


def test_a_key_under_a_read_parent_is_not_reported_dead(section):
    row = next(item for item in section["unread"] if item["data_file"] == DECLARATIONS)
    assert row["keys_read"] >= 2
    assert row["keys_read_through_a_parent"] >= 1
    assert row["unread"] == ["_comment"], row["unread"]


def test_yaml_and_toml_keys_are_read_by_name_and_say_which_reader(section):
    yaml_record = next(item for item in section["files"] if item["path"] == "data/notes.yaml")
    toml_record = next(item for item in section["files"] if item["path"] == "data/settings.toml")
    assert yaml_record["parser"] == "yaml-key-scan"
    assert {"service.name", "service.limits.rate"} <= {row["key"] for row in yaml_record["keys"]}
    assert toml_record["parser"] == "toml-key-scan"
    assert {"engine.workers", "engine.limits.rate"} <= {row["key"] for row in toml_record["keys"]}


def test_the_section_says_what_it_cannot_do(section):
    assert section["schema"] == "blackbox.data_file_keys.v1"
    limits = " ".join(section["limits"])
    assert "run time" in limits
    assert "anchors" in limits
    assert "not followed" in limits


def test_the_answer_is_deterministic(section):
    texts, languages = _texts()
    again = analyse_data_files(texts, languages, None)
    assert json.dumps(section, sort_keys=True) == json.dumps(again, sort_keys=True)
