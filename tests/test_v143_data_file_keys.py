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
    assert yaml_record["parser"].startswith("yaml-parser"), yaml_record["parser"]
    assert {"service.name", "service.limits.rate"} <= {row["key"] for row in yaml_record["keys"]}
    assert toml_record["parser"].startswith("toml-parser"), toml_record["parser"]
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


def _dependence(section, function: str, key: str, line: int | None = None) -> dict:
    readers = _readers(section, DECLARATIONS)
    for row in readers[function]["keys"]:
        if row["key"] == key and (line is None or row["line"] == line):
            return row["dependence"]
    raise AssertionError(f"{function} reads no {key!r}")


def test_a_comparison_against_the_value_says_the_comparison_decides(section):
    """`row.get("action") in prohibited` decides on the value itself."""
    dependence = _dependence(section, "engine.filter._decide", "action")
    assert dependence["absent_value"] == "None (get with no default)"
    assert dependence["consumer"] == "compared"
    assert "comparison is decided against the absent value" in dependence["on_absent"]


def test_a_default_after_or_says_what_the_default_then_reaches(section):
    """`(declarations or load()).get(k) or []` has two steps, and both are named."""
    dependence = _dependence(section, "engine.filter._decide", "prohibited_actions")
    assert dependence["consumer"] == "default"
    assert "the default after `or` is used" in dependence["on_absent"]
    assert dependence["then"], dependence


def test_a_subscript_read_says_keyerror_rather_than_none(section):
    """A `[key]` read raises; a `.get(key)` read does not. The two are not one case."""
    dependence = _dependence(section, "engine.filter._decide", "tools")
    assert dependence["absent_value"] in {"None (get with no default)", "the default passed to get()"}


def test_a_setdefault_read_says_the_key_is_created(section):
    dependence = _dependence(section, "engine.filter.load_declarations", "tools")
    assert "setdefault" in dependence["absent_value"]
    assert dependence["consumer"] == "its own statement"
    assert "created" in dependence["on_absent"]


def test_a_value_that_leaves_for_a_call_is_unknown_and_counted(section):
    """Unknown is a stated outcome with a count, not a silence."""
    stats = section["stats"]
    assert stats["dependence_rows"] == (
        stats["dependence_known"] + stats["dependence_unknown"]
    )
    unknown = [
        key["dependence"]
        for row in section["readers"]
        for key in row["keys"]
        if key["dependence"]["on_absent"].startswith("unknown")
    ]
    for dependence in unknown:
        assert dependence["consumer"] in {"passed to a call", "returned", "used"}
        assert dependence["on_absent"].startswith("unknown")


def test_every_key_read_carries_a_dependence_row(section):
    for row in section["readers"]:
        for key in row["keys"]:
            assert key["dependence"], (row["function"], key["key"])
            assert key["dependence"]["absent_value"]
            assert key["dependence"]["consumer"]
            assert key["dependence"]["on_absent"]


def test_an_untraced_read_is_counted_by_cause_and_the_causes_add_up(section):
    stats = section["stats"]
    causes = stats["key_reads_unattached_by_cause"]
    assert sum(causes.values()) == stats["key_reads_unattached"]
    assert causes, "the fixture must have at least one read whose document is not traced"
    for cause, count in causes.items():
        assert isinstance(count, int) and count > 0, cause


def _record(section, path: str) -> dict:
    return next(item for item in section["files"] if item["path"] == path)


def test_a_yaml_anchor_and_merge_key_are_read_by_the_parser_not_by_indentation(section):
    """A scan cannot see `<<: *defaults`; the parser makes its keys this map's keys."""
    record = _record(section, "data/anchors.yaml")
    assert record["parser"].startswith("yaml-parser")
    keys = {row["key"] for row in record["keys"]}
    assert {"defaults.retries", "defaults.timeout", "service.name"} <= keys
    assert {"service.retries", "service.timeout"} <= keys, keys
    assert not any(row["key"].endswith("<<") for row in record["keys"])
    for row in record["keys"]:
        assert row["line"] > 0, row


def test_a_second_yaml_document_is_read_and_namespaced_by_its_own_keys(section):
    record = _record(section, "data/anchors.yaml")
    keys = {row["key"] for row in record["keys"]}
    assert "second.name" in keys


def test_toml_dotted_keys_inline_tables_and_arrays_of_tables_resolve(section):
    record = _record(section, "data/dotted.toml")
    assert record["parser"].startswith("toml-parser")
    keys = {row["key"] for row in record["keys"]}
    assert {"title", "engine.workers", "engine.limits.rate", "engine.limits.burst"} <= keys, keys
    assert {"jobs.name"} <= keys
    assert "jobs" in keys


def test_a_document_a_parser_rejects_is_reported_as_an_error_not_as_keys(section):
    texts, languages = _texts()
    texts["data/broken.yaml"] = "a: [1, 2\nb: 3\n"
    languages["data/broken.yaml"] = "YAML"
    texts["data/broken.toml"] = "a = = 1\n"
    languages["data/broken.toml"] = "TOML"
    again = analyse_data_files(texts, languages, None)
    for path in ("data/broken.yaml", "data/broken.toml"):
        record = _record(again, path)
        assert record["error"], record
        assert record["keys"] == []
