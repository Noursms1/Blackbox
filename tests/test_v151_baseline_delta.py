"""Baseline and delta: the evidence gate, one condition and one refusal at a time.

Each test here holds one thing a delta is allowed or not allowed to say. Most of
them build the two snapshots directly rather than analysing a tree, because the
question is what the comparison does with a given pair of snapshots, and a real
analysis would make the test depend on the analyser instead of on the rule.

The exceptions are marked where they appear: they run the real collector, which
is the only way to hold that an unreadable file or a failing adapter does not
stop a run, and that a reformat changes nothing.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blackbox import __version__

# ==== SECTION P1:

from blackbox.analysis_identity import describe


class _Adapter:
    def __init__(self, identifier: str, maturity: str = "heuristic"):
        self.id = identifier
        self.maturity = maturity


class _Registry:
    def __init__(self, *adapters: _Adapter):
        self.adapters = tuple(adapters)


def _source_tree(root: Path, files: dict[str, str]) -> Path:
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_the_analyser_digest_is_stable_across_calls(tmp_path: Path):
    root = _source_tree(tmp_path, {"blackbox/rules/python.py": "RULES = 1\n"})
    registry = _Registry(_Adapter("generic"))
    first = describe(registry=registry, root=root)
    second = describe(registry=registry, root=root)
    assert first.digest == second.digest
    assert first.rule_files == 1


def test_adding_a_rule_file_changes_the_analyser_digest(tmp_path: Path):
    root = _source_tree(tmp_path, {"blackbox/rules/python.py": "RULES = 1\n"})
    registry = _Registry(_Adapter("generic"))
    before = describe(registry=registry, root=root)
    (root / "blackbox/rules/go.py").write_text("RULES = 2\n", encoding="utf-8")
    after = describe(registry=registry, root=root)
    assert before.digest != after.digest


def test_a_new_adapter_changes_the_digest_and_its_order_does_not(tmp_path: Path):
    root = _source_tree(tmp_path, {"blackbox/rules/python.py": "RULES = 1\n"})
    one = describe(registry=_Registry(_Adapter("generic")), root=root)
    two = describe(registry=_Registry(_Adapter("generic"), _Adapter("java")), root=root)
    same_set_other_order = describe(
        registry=_Registry(_Adapter("java"), _Adapter("generic")), root=root
    )
    assert one.digest != two.digest
    assert two.digest == same_set_other_order.digest


def test_a_missing_source_directory_is_recorded_rather_than_skipped(tmp_path: Path):
    root = _source_tree(tmp_path, {"blackbox/rules/python.py": "RULES = 1\n"})
    registry = _Registry(_Adapter("generic"))
    without_data = describe(registry=registry, root=root)
    (root / "data/languages").mkdir(parents=True)
    (root / "data/languages/go.json").write_text("{}\n", encoding="utf-8")
    with_data = describe(registry=registry, root=root)
    assert without_data.digest != with_data.digest
    assert without_data.rule_files + 1 == with_data.rule_files


