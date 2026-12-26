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
import shutil
from pathlib import Path

import pytest

from blackbox import __version__
from blackbox.input_manifest import SCHEMA_VERSION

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
    pruned: list[dict[str, str]] | None = None,
    root: str = "",
    source_kind: str = "working_tree",
    schema_version: str = SCHEMA_VERSION,
) -> Baseline:
    outcomes = dict(files or {})
    for entry in items:
        outcomes.setdefault(entry.file, file_outcome(entry.file))
    if not outcomes:
        outcomes["app.py"] = file_outcome("app.py")
    limits: dict[str, object] = {
        "run_complete": run_complete,
        "excerpts": excerpts,
        "severity_kind": severity_kind,
    }
    if pruned is not None:
        limits["walk"] = {"pruned": pruned}
    return Baseline(
        project=project,
        source="tree",
        tree_digest=_tree_digest(outcomes),
        analyser={"digest": analyser, "product": __version__},
        files=outcomes,
        items=list(items),
        coverage=_coverage_of(outcomes, items),
        limits=limits,
        name=name,
        root=root,
        # A record the product writes always carries the contract it was read under. This
        # helper left it out, which a comparison now refuses as `source_kind_missing`: an
        # unrecorded provenance is not the same provenance.
        source_kind=source_kind,
        # The same for the contract version, and named here rather than inherited: a
        # snapshot built by a test is meant to be a record this code would write, so it
        # says which contract it was written under instead of being refused as
        # `schema_version_missing` - or, worse, passing as current without saying so.
        schema_version=schema_version,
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


# ==== SECTION P4:

from blackbox.delta import (
    APPEARED,
    CHANGED,
    DeltaRefused,
    GONE,
    IDENTITY_REBASED,
    LABELS,
    NEWLY_VISIBLE,
    UNCHANGED,
    UNVERIFIED,
    compare,
)


def entry_for(delta, shape: str):
    matches = [entry for entry in delta.entries if entry.shape == shape]
    assert len(matches) == 1, [entry.as_dict() for entry in delta.entries]
    return matches[0]


def test_a_shape_in_a_new_file_appears_with_cause_file_added():
    before = snapshot(items=(), files={"app.py": file_outcome("app.py")})
    after = snapshot(
        items=(item("shape-a", file="new.py"),),
        files={
            "app.py": file_outcome("app.py"),
            "new.py": file_outcome("new.py"),
        },
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (APPEARED, "file_added")


def test_a_shape_in_a_file_read_whole_before_appears_as_source_edited():
    before = snapshot(items=(), files={"app.py": file_outcome("app.py", sha="old")})
    after = snapshot(
        items=(item("shape-a"),), files={"app.py": file_outcome("app.py", sha="new")}
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (APPEARED, "source_edited")


def test_a_shape_in_a_file_the_baseline_did_not_analyse_is_newly_visible():
    before = snapshot(
        items=(),
        files={
            "app.py": file_outcome(
                "app.py", outcome=NOT_ANALYSED, reason=REASON_UNREADABLE, sha="old"
            )
        },
    )
    after = snapshot(
        items=(item("shape-a"),), files={"app.py": file_outcome("app.py", sha="new")}
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (NEWLY_VISIBLE, "coverage_changed")
    assert "not analysed" in entry.basis
    assert entry.evidence["file_before"]["reason"] == REASON_UNREADABLE


def test_a_shape_in_a_file_the_baseline_read_in_part_is_newly_visible():
    before = snapshot(
        items=(),
        files={"app.py": file_outcome("app.py", sha="old", truncated=True)},
    )
    after = snapshot(
        items=(item("shape-a"),), files={"app.py": file_outcome("app.py", sha="new")}
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (NEWLY_VISIBLE, "coverage_changed")
    assert "input budget" in entry.basis


def test_a_shape_already_in_the_baseline_under_another_id_is_identity_rebased():
    before = snapshot(
        items=(
            item("shape-a", identifier="shape-a-copy-1", status="collision", occurrences=2),
            item("shape-a", identifier="shape-a-copy-2", status="collision", occurrences=2, line=40),
        ),
        files={"app.py": file_outcome("app.py", sha="old")},
    )
    after = snapshot(
        items=(item("shape-a", identifier="shape-a"),),
        files={"app.py": file_outcome("app.py", sha="new")},
    )
    delta = compare(before, after)
    rebased = [entry for entry in delta.entries if entry.label == IDENTITY_REBASED]
    assert len(rebased) == 1
    assert rebased[0].evidence["identity_before"] != rebased[0].evidence["identity_after"]
    assert "not a fix" in rebased[0].basis
    assert not [entry for entry in delta.entries if entry.label == APPEARED]


def test_an_empty_excerpt_cannot_be_new():
    before = snapshot(items=(), files={"app.py": file_outcome("app.py", sha="old")})
    after = snapshot(
        items=(item("shape-a", excerpt=""),), files={"app.py": file_outcome("app.py", sha="new")}
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (UNVERIFIED, "excerpt_missing")


def test_a_changed_analyser_refuses_the_comparison_rather_than_explaining_it():
    """A delta may attribute a difference to the code only when the code is the same.

    This used to compare the two sides and label the difference `analysis_changed`,
    which is a correct label on a comparison that should not have been made: the
    digest exists so a reader never has to weigh an explanation against a claim. The
    owner's rule is the refusal, and `tests/test_v166_analyser_digest_covers_the_collector.py`
    holds it against a real stored baseline as well.
    """
    before = snapshot(
        items=(), analyser="analyser-A", files={"app.py": file_outcome("app.py", sha="old")}
    )
    after = snapshot(
        items=(item("shape-a"),), analyser="analyser-B", files={"app.py": file_outcome("app.py", sha="new")}
    )
    with pytest.raises(DeltaRefused) as caught:
        compare(before, after)
    assert caught.value.reason == "analyser_changed"
    assert "analyser-A" in str(caught.value) and "analyser-B" in str(caught.value)


def test_gone_requires_the_place_to_be_read_whole_now():
    before = snapshot(items=(item("shape-a"),), files={"app.py": file_outcome("app.py", sha="old")})
    after = snapshot(
        items=(),
        files={
            "app.py": file_outcome(
                "app.py", sha="new", outcome=NOT_ANALYSED, reason=REASON_UNREADABLE
            )
        },
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (UNVERIFIED, "coverage_changed")
    assert "cannot be read as evidence" in entry.basis


def test_gone_in_a_truncated_file_is_unverified():
    before = snapshot(items=(item("shape-a"),), files={"app.py": file_outcome("app.py", sha="old")})
    after = snapshot(
        items=(), files={"app.py": file_outcome("app.py", sha="new", truncated=True)}
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (UNVERIFIED, "coverage_changed")


def test_gone_after_a_partial_analysis_is_unverified():
    before = snapshot(items=(item("shape-a"),), files={"app.py": file_outcome("app.py", sha="old")})
    after = snapshot(
        items=(),
        files={
            "app.py": file_outcome(
                "app.py",
                sha="new",
                partial=True,
                reason=REASON_ANALYSIS_ERROR,
            )
        },
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (UNVERIFIED, "coverage_changed")
    assert "raised part way" in entry.basis


def test_a_removed_file_is_file_removed():
    before = snapshot(
        items=(item("shape-a", file="pkg/app.py"),),
        files={"pkg/app.py": file_outcome("pkg/app.py", sha="old")},
    )
    after = snapshot(items=(), files={"pkg/other.py": file_outcome("pkg/other.py")})
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (GONE, "file_removed")


def test_a_removed_file_whose_directory_also_vanished_is_unverified():
    before = snapshot(
        items=(item("shape-a", file="pkg/app.py"),),
        files={"pkg/app.py": file_outcome("pkg/app.py", sha="old")},
    )
    after = snapshot(items=(), files={"other/x.py": file_outcome("other/x.py")})
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (UNVERIFIED, "outside_current_tree")


def test_an_identical_tree_with_a_missing_shape_is_an_instability_not_a_fix():
    before = snapshot(items=(item("shape-a"),), files={"app.py": file_outcome("app.py", sha="same")})
    after = snapshot(items=(), files={"app.py": file_outcome("app.py", sha="same")})
    delta = compare(before, after)
    entry = entry_for(delta, "shape-a")
    assert (entry.label, entry.cause) == (UNVERIFIED, "analysis_unstable")
    assert delta.counts["labels"][GONE] == 0


def test_gone_carries_the_adapter_maturity_and_what_a_zero_means():
    before = snapshot(items=(item("shape-a"),), files={"app.py": file_outcome("app.py", sha="old")})
    after = snapshot(items=(), files={"app.py": file_outcome("app.py", sha="new")})
    entry = entry_for(compare(before, after), "shape-a")
    assert entry.label == GONE
    assert entry.evidence["adapter_maturity"] == "heuristic"
    assert "no rule fired" in entry.evidence["what_a_zero_means"]


def test_no_entry_uses_a_verdict_word():
    before = snapshot(
        items=(item("shape-a"), item("shape-b", line=30)),
        files={"app.py": file_outcome("app.py", sha="old")},
    )
    after = snapshot(
        items=(item("shape-c", line=32),),
        files={"app.py": file_outcome("app.py", sha="new")},
    )
    document = json.dumps(compare(before, after).document(), ensure_ascii=False).lower()
    for word in ("fixed", "resolved", "remediated"):
        assert word not in document, word


def test_a_moved_line_is_changed_and_not_a_pair():
    before = snapshot(items=(item("shape-a", line=10),), files={"app.py": file_outcome("app.py", sha="old")})
    after = snapshot(items=(item("shape-a", line=14),), files={"app.py": file_outcome("app.py", sha="new")})
    delta = compare(before, after)
    entry = entry_for(delta, "shape-a")
    assert (entry.label, entry.cause) == (CHANGED, "line_moved")
    assert entry.before["line"] == 10 and entry.after["line"] == 14


def test_a_renamed_file_is_changed_with_the_same_bytes():
    before = snapshot(items=(item("shape-a", file="old.py"),), files={"old.py": file_outcome("old.py", sha="same")})
    after = snapshot(items=(item("shape-a", file="new.py"),), files={"new.py": file_outcome("new.py", sha="same")})
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (CHANGED, "file_renamed")
    assert entry.after["file"] == "new.py"


def test_one_edit_produces_a_gone_an_appeared_and_a_candidate_group():
    before = snapshot(
        items=(item("shape-old", line=10),), files={"app.py": file_outcome("app.py", sha="old")}
    )
    after = snapshot(
        items=(item("shape-new", line=11),), files={"app.py": file_outcome("app.py", sha="new")}
    )
    delta = compare(before, after)
    labels = {entry.shape: entry.label for entry in delta.entries}
    assert labels == {"shape-old": GONE, "shape-new": APPEARED}
    candidates = delta.groups["edit_candidates"]
    assert len(candidates) == 1
    assert candidates[0]["gone"]["shape"] == "shape-old"
    assert candidates[0]["appeared"]["shape"] == "shape-new"
    assert "candidate only" in candidates[0]["note"]


def test_a_delta_across_two_projects_is_refused():
    before = snapshot(items=(), project="proj")
    after = snapshot(items=(), project="another-proj")
    with pytest.raises(DeltaRefused) as refused:
        compare(before, after)
    assert refused.value.reason == "different_project"
    assert refused.value.code == 4


def test_a_run_that_did_not_complete_is_refused():
    before = snapshot(items=(), run_complete=False)
    after = snapshot(items=())
    with pytest.raises(DeltaRefused) as refused:
        compare(before, after)
    assert refused.value.reason == "incomplete_run"


def test_fields_recorded_in_different_forms_are_not_compared():
    before = snapshot(
        items=(item("shape-a", severity="3"),),
        files={"app.py": file_outcome("app.py", sha="old")},
        severity_kind="index",
    )
    after = snapshot(
        items=(item("shape-a", severity="high"),),
        files={"app.py": file_outcome("app.py", sha="new")},
        severity_kind="label",
    )
    delta = compare(before, after)
    assert "severity" not in delta.compared_fields
    assert entry_for(delta, "shape-a").label == UNCHANGED


def test_the_headline_is_partial_when_one_side_did_not_analyse_everything():
    before = snapshot(
        items=(),
        files={
            "app.py": file_outcome("app.py"),
            "vendor/x.dll": file_outcome(
                "vendor/x.dll", outcome=NOT_ANALYSED, reason="binary", language="Unknown"
            ),
        },
    )
    after = snapshot(items=(), files={"app.py": file_outcome("app.py")})
    delta = compare(before, after)
    assert delta.headline["partial"] is True
    assert "partial" in delta.headline["note"]
    assert delta.coverage["baseline"]["not_analysed"] == 1


def test_the_same_comparison_produces_the_same_document():
    before = snapshot(items=(item("shape-a"), item("shape-b", line=30)), files={"app.py": file_outcome("app.py", sha="old")})
    after = snapshot(items=(item("shape-b", line=31), item("shape-c", line=50)), files={"app.py": file_outcome("app.py", sha="new")})
    first = compare(before, after).document()
    second = compare(before, after).document()
    first.pop("created_at")
    second.pop("created_at")
    assert first == second
    assert first["delta_id"]
    assert set(first["counts"]["labels"]) == set(LABELS)


def test_a_reformat_changes_no_entry(tmp_path: Path):
    """The identity work held end to end: whitespace is not a change."""

    from blackbox.baseline import from_tree

    root = tmp_path / "tree"
    root.mkdir()
    source = root / "app.py"
    source.write_text(
        "def main():\n"
        "    password = 'hunter2'\n"
        "    return password\n",
        encoding="utf-8",
    )
    before = from_tree(root, project="reformat", name="before")
    source.write_text(
        "def main():  \n"
        "        password  =  'hunter2'   \n"
        "    return   password\n",
        encoding="utf-8",
    )
    after = from_tree(root, project="reformat", name="after")
    delta = compare(before, after)
    moved = [entry.as_dict() for entry in delta.entries if entry.label != UNCHANGED]
    assert moved == []
    assert before.tree_digest != after.tree_digest
    assert before.items and after.items


# ==== SECTION P5:

from blackbox.paths import PRUNED_IGNORED, collect_source_files, walk_source_files

#: A file whose content is a finding, so a baseline of the tree carries one item
#: in it and the comparison has something to call gone or moved.
FINDING = 'API_KEY = "AKIAIOSFODNN7EXAMPLE"\n\ndef m():\n    return 1\n'


def _tree_with_a_finding(root: Path) -> Path:
    (root / "pkg").mkdir(parents=True)
    (root / "pkg/app.py").write_text(FINDING, encoding="utf-8")
    (root / "pkg/other.py").write_text("def o():\n    return 2\n", encoding="utf-8")
    return root


def test_the_walk_records_the_directories_it_did_not_enter(tmp_path: Path):
    """A pruned directory is a place the analysis has no record of, so it is named."""

    root = _tree_with_a_finding(tmp_path / "tree")
    (root / "pkg/bin").mkdir()
    (root / "pkg/bin/app.py").write_text(FINDING, encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules/x.js").write_text("x\n", encoding="utf-8")

    walk = walk_source_files(root)
    assert [(entry.path, entry.reason) for entry in walk.pruned] == [
        ("node_modules", PRUNED_IGNORED),
        ("pkg/bin", PRUNED_IGNORED),
    ]
    assert {path.relative_to(root).as_posix() for path in walk.files} == {
        "pkg/app.py",
        "pkg/other.py",
    }
    # The entry point every other caller uses returns exactly what it returned
    # before the walk grew a record of what it skipped.
    assert collect_source_files(root) == (walk.files, walk.skipped)


def test_a_file_moved_into_an_ignored_directory_is_not_a_removal(tmp_path: Path):
    """D1: the move and the deletion were one delta, byte for byte, until this.

    The move is the case the measurement found: a file that carries a finding is
    moved into `bin/`, which the walk does not enter, so it leaves the analysed
    set without anything being deleted. The deletion beside it is the same tree
    with the same file removed. The two must not read the same.
    """

    from blackbox.baseline import from_tree

    before_tree = _tree_with_a_finding(tmp_path / "before")
    before = from_tree(before_tree, project="corpus", name="before")

    moved_tree = tmp_path / "moved"
    shutil.copytree(before_tree, moved_tree)
    (moved_tree / "pkg/bin").mkdir()
    (moved_tree / "pkg/app.py").rename(moved_tree / "pkg/bin/app.py")
    moved = from_tree(moved_tree, project="corpus", name="after-move")

    deleted_tree = tmp_path / "deleted"
    shutil.copytree(before_tree, deleted_tree)
    (deleted_tree / "pkg/app.py").unlink()
    deleted = from_tree(deleted_tree, project="corpus", name="after-delete")

    shape = before.items[0].shape
    moved_delta = compare(before, moved)
    deleted_delta = compare(before, deleted)
    moved_entry = entry_for(moved_delta, shape)
    deleted_entry = entry_for(deleted_delta, shape)

    pruned = moved.pruned_directories()
    assert [(entry["path"], entry["reason"]) for entry in pruned] == [
        ("pkg/bin", PRUNED_IGNORED)
    ]
    assert pruned[0]["files"] == 1 and pruned[0]["digest"]
    assert deleted.pruned_directories() == []
    assert (moved_entry.label, moved_entry.cause) == (UNVERIFIED, "content_present_elsewhere")
    assert moved_entry.evidence["content_at"] == ["pkg/bin/app.py"]
    assert (deleted_entry.label, deleted_entry.cause) == (GONE, "file_removed")
    assert moved_delta.id != deleted_delta.id
    assert moved_delta.counts["labels"][GONE] == 0


def test_a_removal_is_refused_when_the_snapshot_cannot_say_what_it_pruned():
    """A snapshot read from a document has no tree to read, so it cannot rule a move out."""

    before = snapshot(
        items=(item("shape-a", file="pkg/app.py"),),
        files={"pkg/app.py": file_outcome("pkg/app.py", sha="old")},
    )
    after = snapshot(
        items=(),
        files={"pkg/other.py": file_outcome("pkg/other.py")},
        pruned=[{"path": "pkg/bin", "reason": PRUNED_IGNORED}],
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (UNVERIFIED, "content_not_read")
    assert entry.evidence["pruned"] == [{"path": "pkg/bin", "reason": PRUNED_IGNORED}]


def test_a_copy_that_was_always_there_does_not_make_a_deletion_a_move():
    """The content has to be somewhere it was not, or it says nothing about this file."""

    before = snapshot(
        items=(item("shape-a", file="pkg/app.py"),),
        files={
            "pkg/app.py": file_outcome("pkg/app.py", sha="same"),
            "pkg/copy.py": file_outcome("pkg/copy.py", sha="same"),
        },
    )
    after = snapshot(
        items=(),
        files={"pkg/copy.py": file_outcome("pkg/copy.py", sha="same")},
    )
    entry = entry_for(compare(before, after), "shape-a")
    assert (entry.label, entry.cause) == (GONE, "file_removed")


def test_a_change_between_the_walk_and_the_comparison_is_recorded_not_absorbed(tmp_path: Path):
    """The second reading of the tree carries its time and what it saw.

    The comparison reads the pruned directories to find out where a file's
    content went, and that is a reading of a second moment. Here the moved file
    is deleted after the snapshot was taken and before anything compares: a
    comparison that read the tree and said nothing about when would report a
    removal of a file that was in the tree when the snapshot was made.
    """

    from blackbox.baseline import from_tree

    before_tree = _tree_with_a_finding(tmp_path / "before")
    before = from_tree(before_tree, project="corpus", name="before")

    moved_tree = tmp_path / "moved"
    shutil.copytree(before_tree, moved_tree)
    (moved_tree / "pkg/bin").mkdir()
    (moved_tree / "pkg/app.py").rename(moved_tree / "pkg/bin/app.py")
    moved = from_tree(moved_tree, project="corpus", name="after-move")

    (moved_tree / "pkg/bin/app.py").unlink()

    shape = before.items[0].shape
    entry = entry_for(compare(before, moved), shape)
    assert (entry.label, entry.cause) == (UNVERIFIED, "content_changed_since_the_walk")
    read = entry.evidence["content_read"]
    assert read["same_tree"] is False
    assert read["read_at"]
    assert read["pruned_at_walk"] != read["pruned_at_read"]
    assert read["pruned_at_walk"]["files"] == 1


def test_a_reading_of_the_tree_is_never_absorbed_without_its_time(tmp_path: Path):
    """Every row that read the tree carries when it read it and whether it was the same tree."""

    from blackbox.baseline import from_tree

    before_tree = _tree_with_a_finding(tmp_path / "before")
    before = from_tree(before_tree, project="corpus", name="before")

    moved_tree = tmp_path / "moved"
    shutil.copytree(before_tree, moved_tree)
    (moved_tree / "pkg/bin").mkdir()
    (moved_tree / "pkg/app.py").rename(moved_tree / "pkg/bin/app.py")
    moved = from_tree(moved_tree, project="corpus", name="after-move")

    deleted_tree = tmp_path / "deleted"
    shutil.copytree(before_tree, deleted_tree)
    (deleted_tree / "pkg/app.py").unlink()
    deleted = from_tree(deleted_tree, project="corpus", name="after-delete")

    shape = before.items[0].shape
    moved_entry = entry_for(compare(before, moved), shape)
    read = moved_entry.evidence["content_read"]
    assert moved_entry.evidence["content_at"] == ["pkg/bin/app.py"]
    assert read["read_at"] and read["same_tree"] is True
    assert read["pruned_at_walk"] == read["pruned_at_read"]

    # A tree with nothing pruned needs no second reading, and the row says so by
    # carrying none rather than by carrying an empty one.
    deleted_entry = entry_for(compare(before, deleted), shape)
    assert "content_read" not in deleted_entry.evidence


def test_a_cause_nobody_enumerated_fails_at_the_row_that_carries_it():
    """The vocabulary is enforced where the row is built, not only documented.

    The rollup raises on a state and reason it does not know rather than dropping the
    row; this is the same rule for the delta's causes. A cause added in a hurry must
    fail here, not reach a reader as an unrecognised word in a field that looks like
    the others.
    """
    from blackbox.delta import CAUSES, Entry

    with pytest.raises(ValueError) as refused:
        Entry(shape="file", label="moved", cause="a_cause_nobody_enumerated")
    assert "not one of the enumerated causes" in str(refused.value)

    # And the cause this work added is in the vocabulary rather than beside it.
    assert "content_changed_since_the_walk" in CAUSES
