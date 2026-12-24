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


# ==== SECTION P2:

from blackbox.fileoutcome import (
    ANALYSED,
    NOT_ANALYSED,
    REASON_ANALYSIS_ERROR,
    REASON_UNREADABLE,
)


def test_a_file_that_cannot_be_read_is_recorded_and_does_not_stop_the_run(tmp_path: Path):
    from blackbox.ledger import engine

    root = tmp_path / "tree"
    root.mkdir()
    (root / "good.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    unreadable = root / "bad.py"
    unreadable.write_text("def main():\n    return 2\n", encoding="utf-8")
    unreadable.chmod(0o000)
    try:
        collection = engine.collect_with_outcomes(root)
    finally:
        unreadable.chmod(0o644)
    assert collection.outcomes["good.py"].outcome == ANALYSED
    assert collection.outcomes["bad.py"].outcome == NOT_ANALYSED
    assert collection.outcomes["bad.py"].reason == REASON_UNREADABLE
    assert collection.outcomes["bad.py"].read_whole is False
    # The good file is still read: one unreadable file is not a tree that cannot
    # be analysed.
    assert collection.file_meta["good.py"]["language"] == "Python"


def test_an_adapter_that_raises_leaves_a_partial_outcome(tmp_path: Path, monkeypatch):
    from blackbox.ledger import engine

    class Exploding:
        id = "exploding"
        maturity = "heuristic"

        def supports(self, language: str) -> bool:
            return True

        def extract_dependencies(self, *args, **kwargs):
            raise RuntimeError("adapter blew up")

        def extract_symbols(self, *args, **kwargs):
            return []

        def extract_business_rules(self, *args, **kwargs):
            return []

        def extract_findings(self, *args, **kwargs):
            return []

    class Registry:
        adapters = (Exploding(),)

        def resolve(self, language: str):
            return self.adapters[0]

        def finding_adapters(self, language: str):
            return []

    root = tmp_path / "tree"
    root.mkdir()
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    monkeypatch.setattr(engine, "default_registry", lambda: Registry())
    collection = engine.collect_with_outcomes(root)
    outcome = collection.outcomes["app.py"]
    assert outcome.outcome == ANALYSED
    assert outcome.partial is True
    assert outcome.reason == REASON_ANALYSIS_ERROR
    assert "RuntimeError" in outcome.note
    assert outcome.read_whole is False


# ==== SECTION P3:

from blackbox.baseline import (
    Baseline,
    BaselineItem,
    SCHEMA,
    _coverage_of,
    _tree_digest,
)
from blackbox.fileoutcome import FileOutcome


def file_outcome(
    path: str,
    *,
    sha: str = "",
    outcome: str = ANALYSED,
    reason: str = "",
    partial: bool = False,
    truncated: bool = False,
    language: str = "Python",
    maturity: str = "heuristic",
) -> FileOutcome:
    return FileOutcome(
        path=path,
        sha256=sha or f"sha-of-{path}",
        language=language,
        maturity=maturity,
        outcome=outcome,
        reason=reason,
        partial=partial,
        truncated=truncated,
    )


def item(
    shape: str,
    *,
    identifier: str = "",
    file: str = "app.py",
    line: int = 10,
    method: str = "main",
    severity: str = "3",
    status: str = "unique",
    occurrences: int = 1,
    excerpt: str = "x = 1",
    title: str = "Hardcoded value",
    reason_code: str = "SEC-SECRET",
) -> BaselineItem:
    return BaselineItem(
        shape=shape,
        identifier=identifier or shape,
        identity_status=status,
        identity_occurrences=occurrences,
        reason_code=reason_code,
        title=title,
        severity=severity,
        file=file,
        line=line,
        method=method,
        excerpt=excerpt,
    )


def snapshot(
    *,
    items: tuple[BaselineItem, ...] = (),
    files: dict[str, FileOutcome] | None = None,
    project: str = "proj",
    analyser: str = "analyser-A",
    name: str = "snapshot",
    run_complete: bool = True,
    excerpts: bool = True,
    severity_kind: str = "index",
) -> Baseline:
    outcomes = dict(files or {})
    for entry in items:
        outcomes.setdefault(entry.file, file_outcome(entry.file))
    if not outcomes:
        outcomes["app.py"] = file_outcome("app.py")
    return Baseline(
        project=project,
        source="tree",
        tree_digest=_tree_digest(outcomes),
        analyser={"digest": analyser, "product": __version__},
        files=outcomes,
        items=list(items),
        coverage=_coverage_of(outcomes, items),
        limits={
            "run_complete": run_complete,
            "excerpts": excerpts,
            "severity_kind": severity_kind,
        },
        name=name,
    )


def test_a_baseline_round_trips_through_its_document():
    original = snapshot(items=(item("shape-a"),))
    loaded = Baseline.load(json.loads(json.dumps(original.document())))
    assert loaded.id == original.id
    assert loaded.items[0].shape == "shape-a"
    assert loaded.document()["schema"] == SCHEMA


def test_a_baseline_edited_after_it_was_taken_is_refused():
    document = snapshot(items=(item("shape-a"),)).document()
    document["items"][0]["line"] = 99
    with pytest.raises(ValueError, match="edited after it was taken"):
        Baseline.load(document)


def test_the_timestamp_is_outside_the_id():
    original = snapshot(items=(item("shape-a"),))
    document = original.document()
    document["created_at"] = "2030-01-01T00:00:00+00:00"
    assert document["baseline_id"] == original.id


def test_a_run_with_a_file_it_could_not_read_is_not_complete():
    baseline = snapshot(
        files={
            "app.py": file_outcome("app.py"),
            "bad.py": file_outcome(
                "bad.py", outcome=NOT_ANALYSED, reason=REASON_UNREADABLE
            ),
        }
    )
    assert baseline.complete is False
    assert baseline.coverage["not_analysed"] == 1
    assert baseline.coverage["reasons"][REASON_UNREADABLE] == 1


