"""What changed between two baselines, and what this comparison refuses to claim.

The product exists to answer what a change affects, so a delta that overstates
what changed is worse than no delta. Two rules carry that:

- a shape is grouped by ``identity_shape`` and never by id, because an id moves
  when the number of copies of a shape changes and that movement is not a fix
  (see ``docs/FINDING_IDENTITY.md``);
- an entry may say a finding is new, or gone, only when the evidence supports it.
  Every way that evidence can fail has its own label, so the reason sits on the
  row rather than in a footnote.

The labels, and what each one claims:

- ``appeared``: this shape is here and was not;
- ``gone``: the analyser looked, read the place whole, and did not find it;
- ``changed``: it is in both, and a fact a reader acts on moved;
- ``unverified``: it was there and is not now, and this comparison cannot say
  why - the place was not read, was read in part, the analysis is unstable, or
  the file's content is in the tree at a path the walk did not enter;
- ``unchanged``: in both, nothing moved;
- ``newly_visible``: it is here now, and the baseline could not have seen it -
  the file was not analysed, was read in part, or its language had no rule;
- ``identity_rebased``: the shape was here before under another id, because the
  number of copies of it changed.

There is no vocabulary of fixed or resolved anywhere in this module. Presence is
what a comparison can establish; correctness is not.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

from blackbox.baseline import Baseline, BaselineItem
from blackbox.fileoutcome import FileOutcome
from blackbox.gaps import LIMIT_BY_MATURITY
from blackbox.paths import (
    PrunedDirectory,
    paths_with_content,
    read_pruned_state,
    recorded_pruned_state,
)

SCHEMA = "blackbox.delta.v1"

APPEARED = "appeared"
GONE = "gone"
CHANGED = "changed"
UNVERIFIED = "unverified"
UNCHANGED = "unchanged"
NEWLY_VISIBLE = "newly_visible"
IDENTITY_REBASED = "identity_rebased"

LABELS: tuple[str, ...] = (
    APPEARED,
    GONE,
    CHANGED,
    UNVERIFIED,
    UNCHANGED,
    NEWLY_VISIBLE,
    IDENTITY_REBASED,
)

CAUSE_SOURCE_EDITED = "source_edited"
CAUSE_FILE_ADDED = "file_added"
CAUSE_FILE_REMOVED = "file_removed"
CAUSE_FILE_RENAMED = "file_renamed"
CAUSE_LINE_MOVED = "line_moved"
CAUSE_FIELD_CHANGED = "field_changed"
CAUSE_ANALYSER_CHANGED = "analyser_changed"
CAUSE_COVERAGE_CHANGED = "coverage_changed"
CAUSE_IDENTITY_REBASED = "identity_rebased"
CAUSE_ANALYSIS_UNSTABLE = "analysis_unstable"
CAUSE_EXCERPT_MISSING = "excerpt_missing"
CAUSE_OUTSIDE_TREE = "outside_current_tree"
CAUSE_CONTENT_ELSEWHERE = "content_present_elsewhere"
CAUSE_CONTENT_UNREAD = "content_not_read"
CAUSE_CONTENT_CHANGED = "content_changed_since_the_walk"
CAUSE_UNCHANGED = "unchanged"

CAUSES: tuple[str, ...] = (
    CAUSE_SOURCE_EDITED,
    CAUSE_FILE_ADDED,
    CAUSE_FILE_REMOVED,
    CAUSE_FILE_RENAMED,
    CAUSE_LINE_MOVED,
    CAUSE_FIELD_CHANGED,
    CAUSE_ANALYSER_CHANGED,
    CAUSE_COVERAGE_CHANGED,
    CAUSE_IDENTITY_REBASED,
    CAUSE_ANALYSIS_UNSTABLE,
    CAUSE_EXCERPT_MISSING,
    CAUSE_OUTSIDE_TREE,
    CAUSE_CONTENT_ELSEWHERE,
    CAUSE_CONTENT_UNREAD,
    CAUSE_CONTENT_CHANGED,
    CAUSE_UNCHANGED,
)

ATTRIBUTION_SOURCE = "source_changed"
ATTRIBUTION_ANALYSIS = "analysis_changed"

# The fields a reader acts on. A field one side did not record, or recorded in a
# different form, is not compared and not reported as a change.
COMPARED_FIELDS: tuple[str, ...] = (
    "file",
    "line",
    "severity",
    "identity_status",
    "identity_occurrences",
)

# Labels that are a claim about the code rather than a refusal. Only these can
# be attributed to a change in the source.
CLAIM_LABELS: frozenset[str] = frozenset({APPEARED, GONE, CHANGED})

EDIT_CANDIDATE_LINES = 3


class DeltaRefused(ValueError):
    """A comparison this tool will not make, with the reason and an exit code."""

    def __init__(self, reason: str, message: str, *, code: int = 4):
        super().__init__(message)
        self.reason = reason
        self.code = code


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()[:16]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Entry:
    """One shape, and what this comparison can say about it."""

    shape: str
    label: str
    cause: str
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None
    evidence: dict[str, Any] = field(default_factory=dict)
    basis: str = ""

    def __post_init__(self) -> None:
        """A cause nobody enumerated is a row nobody can classify.

        The rollup raises rather than dropping a state and reason it does not know;
        this is the same rule one layer down. A cause added in a hurry fails here, at
        the row that carries it, instead of reaching a reader as an unrecognised word
        in a field that looks like the others.
        """
        if self.cause not in CAUSES:
            raise ValueError(
                "cause %r is not one of the enumerated causes (%s)"
                % (self.cause, ", ".join(CAUSES))
            )

    def as_dict(self) -> dict[str, Any]:
        return {
            "shape": self.shape,
            "label": self.label,
            "cause": self.cause,
            "before": self.before,
            "after": self.after,
            "evidence": self.evidence,
            "basis": self.basis,
        }

    def sort_key(self) -> tuple[Any, ...]:
        row = self.after or self.before or {}
        line = row.get("line")
        return (
            str(row.get("file") or ""),
            line if isinstance(line, int) else -1,
            self.shape,
            self.label,
        )


def _item_row(item: BaselineItem) -> dict[str, Any]:
    return {
        "id": item.identifier,
        "title": item.title,
        "reason_code": item.reason_code,
        "file": item.file,
        "line": item.line,
        "severity": item.severity,
        "method": item.method,
        "identity_status": item.identity_status,
        "identity_occurrences": item.identity_occurrences,
    }


def _file_row(outcome: FileOutcome | None) -> dict[str, Any] | None:
    if outcome is None:
        return None
    return {
        "path": outcome.path,
        "sha256": outcome.sha256,
        "language": outcome.language,
        "maturity": outcome.maturity,
        "outcome": outcome.outcome,
        "reason": outcome.reason,
        "read_as": outcome.read_as,
        "partial": outcome.partial,
        "truncated": outcome.truncated,
        "read_whole": outcome.read_whole,
    }


def _absence_reason(outcome: FileOutcome | None) -> str:
    if outcome is None:
        return "the file is not in this analysis"
    if outcome.outcome != "analysed":
        return f"the file was not analysed ({outcome.outcome}{': ' + outcome.reason if outcome.reason else ''})"
    if outcome.partial:
        return "the file was read and the analysis raised part way through it"
    if outcome.truncated:
        return "the file was read only up to the input budget"
    return "the file was read whole"


def _comparable_fields(baseline: Baseline, current: Baseline) -> tuple[str, ...]:
    """The fields both sides recorded, in the same form."""

    fields = list(COMPARED_FIELDS)
    baseline_kind = baseline.limits.get("severity_kind")
    current_kind = current.limits.get("severity_kind")
    if baseline_kind != current_kind:
        fields.remove("severity")
    return tuple(fields)


def _has_ancestor(path: str, paths: Iterable[str]) -> bool:
    """Whether any directory above this path is present in the other tree."""

    parts = path.split("/")
    if len(parts) < 2:
        return False
    for index in range(len(parts) - 1, 0, -1):
        prefix = "/".join(parts[:index]) + "/"
        if any(candidate.startswith(prefix) for candidate in paths):
            return True
    return False


class _Comparison:
    def __init__(self, baseline: Baseline, current: Baseline):
        self.baseline = baseline
        self.current = current
        self.analyser_same = baseline.analyser_digest == current.analyser_digest
        self.identical_inputs = self.analyser_same and baseline.tree_digest == current.tree_digest
        self.attribution = ATTRIBUTION_SOURCE if self.analyser_same else ATTRIBUTION_ANALYSIS
        self.compared_fields = _comparable_fields(baseline, current)
        self.entries: list[Entry] = []
        self.refused: dict[str, int] = {}

    # -- helpers ---------------------------------------------------------

    def _refuse_entry(self, cause: str) -> None:
        self.refused[cause] = self.refused.get(cause, 0) + 1

    def _content_read(self, item: BaselineItem) -> dict[str, Any]:
        """Where this file's content is, when that was read, and whether the tree is the same.

        A file that is absent from the analysis is either gone or somewhere the
        walk did not look, and only the tree can say which. Reading the tree is
        not free of consequences: it is a second reading of a second moment, so
        the read carries its time and the identity of what it saw. When the
        pruned area has changed since the walk, the reading is about a tree this
        snapshot never saw, and it is refused rather than used.

        Only a path the baseline did not already hold the content at counts: a
        copy that was always there says nothing about where this file went.
        """

        before = self.baseline.files.get(item.file)
        digest = before.sha256 if before is not None else ""
        if not digest:
            return {"paths": [], "usable": True}
        here = {path for path, outcome in self.current.files.items() if outcome.sha256 == digest}
        there = {path for path, outcome in self.baseline.files.items() if outcome.sha256 == digest}

        def new_paths() -> list[str]:
            return sorted(path for path in here if path not in there)

        pruned_entries = self.current.pruned_directories()
        if not pruned_entries:
            # Nothing was pruned, so the walk covered the tree and there is
            # nothing outside the analysis to read.
            return {"paths": new_paths(), "usable": True}
        read: dict[str, Any] = {
            "read_at": utc_now(),
            "pruned_at_walk": recorded_pruned_state(pruned_entries),
            "pruned_at_read": None,
            "same_tree": None,
            "usable": False,
        }
        root = self.current.root_path
        if root is None:
            read["why"] = "this snapshot carries no tree to read"
            return {**read, "paths": new_paths()}
        pruned = [PrunedDirectory(entry["path"], entry["reason"]) for entry in pruned_entries]
        state = read_pruned_state(root, pruned_entries)
        read["pruned_at_read"] = state
        read["same_tree"] = state == read["pruned_at_walk"]
        read["usable"] = bool(read["same_tree"])
        if read["same_tree"]:
            here.update(
                paths_with_content(
                    root,
                    digest,
                    size=before.size_bytes if before is not None else 0,
                    pruned=pruned,
                )
            )
        return {**read, "paths": new_paths()}

    def _evidence(self, item: BaselineItem, other: BaselineItem | None = None) -> dict[str, Any]:
        baseline_file = self.baseline.files.get(item.file)
        current_file = self.current.files.get(item.file)
        evidence = {
            "analyser_same": self.analyser_same,
            "baseline_analyser": self.baseline.analyser_digest,
            "current_analyser": self.current.analyser_digest,
            "file_before": _file_row(baseline_file),
            "file_after": _file_row(current_file),
            "tree_before": self.baseline.tree_digest,
            "tree_after": self.current.tree_digest,
            "identity_status": item.identity_status,
            "identity_occurrences": item.identity_occurrences,
        }
        maturity = (current_file or baseline_file).maturity if (current_file or baseline_file) else ""
        if maturity:
            evidence["adapter_maturity"] = maturity
            evidence["what_a_zero_means"] = LIMIT_BY_MATURITY.get(
                maturity, LIMIT_BY_MATURITY["unsupported"]
            )
        if other is not None:
            evidence["identity_before"] = item.identifier
            evidence["identity_after"] = other.identifier
        return evidence

    # -- the five labels -------------------------------------------------

    def _appeared(self, item: BaselineItem) -> Entry:
        evidence = self._evidence(item)
        if self.baseline.limits.get("excerpts", True) and not item.excerpt:
            self._refuse_entry(CAUSE_EXCERPT_MISSING)
            return Entry(
                shape=item.shape,
                label=UNVERIFIED,
                cause=CAUSE_EXCERPT_MISSING,
                after=_item_row(item),
                evidence=evidence,
                basis=(
                    "the finding carries no excerpt, so its shape may be shared with "
                    "findings whose text was not read; it cannot be called new"
                ),
            )
        if not self.analyser_same:
            self._refuse_entry(CAUSE_ANALYSER_CHANGED)
            return Entry(
                shape=item.shape,
                label=APPEARED,
                cause=CAUSE_ANALYSER_CHANGED,
                after=_item_row(item),
                evidence=evidence,
                basis=(
                    "this shape is present now and was not in the baseline, but the "
                    "analyser changed between the two runs, so the difference is not "
                    "evidence about the code"
                ),
            )
        if self.identical_inputs:
            self._refuse_entry(CAUSE_ANALYSIS_UNSTABLE)
            return Entry(
                shape=item.shape,
                label=UNVERIFIED,
                cause=CAUSE_ANALYSIS_UNSTABLE,
                after=_item_row(item),
                evidence=evidence,
                basis=(
                    "the analyser and the tree are identical on both sides and this "
                    "shape is present only on one, which is an instability in the "
                    "analysis rather than a change in the code"
                ),
            )
        before_file = self.baseline.files.get(item.file)
        if before_file is None:
            return Entry(
                shape=item.shape,
                label=APPEARED,
                cause=CAUSE_FILE_ADDED,
                after=_item_row(item),
                evidence=evidence,
                basis=(
                    f"{item.file} was not in the baseline's file list at all, so this "
                    "shape could not have been reported before"
                ),
            )
        if before_file.read_whole:
            return Entry(
                shape=item.shape,
                label=APPEARED,
                cause=CAUSE_SOURCE_EDITED,
                after=_item_row(item),
                evidence=evidence,
                basis=(
                    f"{item.file} was read whole in the baseline and this shape was not "
                    "in it, so the shape is new to the tree"
                ),
            )
        self._refuse_entry(CAUSE_COVERAGE_CHANGED)
        return Entry(
            shape=item.shape,
            label=NEWLY_VISIBLE,
            cause=CAUSE_COVERAGE_CHANGED,
            after=_item_row(item),
            evidence=evidence,
            basis=(
                "this shape is present now and could not have been reported in the "
                f"baseline, because {_absence_reason(before_file)}"
            ),
        )

    def _gone(self, item: BaselineItem) -> Entry:
        evidence = self._evidence(item)
        if not self.analyser_same:
            self._refuse_entry(CAUSE_ANALYSER_CHANGED)
            return Entry(
                shape=item.shape,
                label=GONE,
                cause=CAUSE_ANALYSER_CHANGED,
                before=_item_row(item),
                evidence=evidence,
                basis=(
                    "this shape was in the baseline and is not now, but the analyser "
                    "changed between the two runs, so its absence is not evidence "
                    "about the code"
                ),
            )
        after_file = self.current.files.get(item.file)
        if after_file is None:
            read = self._content_read(item)
            if read["paths"]:
                self._refuse_entry(CAUSE_CONTENT_ELSEWHERE)
                return Entry(
                    shape=item.shape,
                    label=UNVERIFIED,
                    cause=CAUSE_CONTENT_ELSEWHERE,
                    before=_item_row(item),
                    evidence={**evidence, "content_at": read["paths"], "content_read": read},
                    basis=(
                        f"the content of {item.file} is in this tree at "
                        f"{', '.join(read['paths'])}, a path it was not at in the baseline, so "
                        "the file was not removed from the tree; whether it was moved or "
                        "copied there is not something this comparison can see"
                    ),
                )
            if not read.get("usable"):
                cause = (
                    CAUSE_CONTENT_CHANGED
                    if read.get("same_tree") is False
                    else CAUSE_CONTENT_UNREAD
                )
                self._refuse_entry(cause)
                return Entry(
                    shape=item.shape,
                    label=UNVERIFIED,
                    cause=cause,
                    before=_item_row(item),
                    evidence={
                        **evidence,
                        "pruned": self.current.pruned_directories(),
                        "content_read": read,
                    },
                    basis=(
                        f"{item.file} is not in this analysis, and this comparison could not "
                        "read the directories its walk did not enter on the tree the snapshot "
                        f"was taken from ({read.get('why') or 'the tree changed between the walk and the comparison'}), "
                        "so the file may be in one of them: a removal is not a claim this "
                        "comparison can make"
                    ),
                )
            if not _has_ancestor(item.file, self.current.paths()):
                self._refuse_entry(CAUSE_OUTSIDE_TREE)
                return Entry(
                    shape=item.shape,
                    label=UNVERIFIED,
                    cause=CAUSE_OUTSIDE_TREE,
                    before=_item_row(item),
                    evidence=evidence,
                    basis=(
                        f"{item.file} is not in this analysis and neither is any "
                        "directory above it, so this is not a removal that can be read "
                        "from here"
                    ),
                )
            if self.identical_inputs:
                self._refuse_entry(CAUSE_ANALYSIS_UNSTABLE)
                return Entry(
                    shape=item.shape,
                    label=UNVERIFIED,
                    cause=CAUSE_ANALYSIS_UNSTABLE,
                    before=_item_row(item),
                    evidence=evidence,
                    basis=(
                        "the analyser and the tree are identical on both sides and this "
                        "shape is present only on one, which is an instability in the "
                        "analysis rather than a change in the code"
                    ),
                )
            return Entry(
                shape=item.shape,
                label=GONE,
                cause=CAUSE_FILE_REMOVED,
                before=_item_row(item),
                evidence={**evidence, **({"content_read": read} if "read_at" in read else {})},
                basis=(
                    f"{item.file} is no longer in the tree: the directory above it is still "
                    "there, and no file in the tree carries its content, so the file was "
                    "removed"
                ),
            )
        if self.identical_inputs:
            self._refuse_entry(CAUSE_ANALYSIS_UNSTABLE)
            return Entry(
                shape=item.shape,
                label=UNVERIFIED,
                cause=CAUSE_ANALYSIS_UNSTABLE,
                before=_item_row(item),
                evidence=evidence,
                basis=(
                    "the analyser and the tree are identical on both sides and this "
                    "shape is present only on one, which is an instability in the "
                    "analysis rather than a change in the code"
                ),
            )
        if not after_file.read_whole:
            self._refuse_entry(CAUSE_COVERAGE_CHANGED)
            return Entry(
                shape=item.shape,
                label=UNVERIFIED,
                cause=CAUSE_COVERAGE_CHANGED,
                before=_item_row(item),
                evidence=evidence,
                basis=(
                    "this shape is not in this analysis, and the place it lived cannot "
                    f"be read as evidence: {_absence_reason(after_file)}"
                ),
            )
        return Entry(
            shape=item.shape,
            label=GONE,
            cause=CAUSE_SOURCE_EDITED,
            before=_item_row(item),
            evidence=evidence,
            basis=(
                f"{item.file} was read whole in both runs and this shape is no longer "
                "present in it; the shape is no longer present, and whether the problem "
                "it named is addressed is not something this comparison can see"
            ),
        )

    def _changed(self, before: BaselineItem, after: BaselineItem) -> Entry:
        evidence = self._evidence(before, after)
        if before.identifier != after.identifier:
            self._refuse_entry(CAUSE_IDENTITY_REBASED)
            return Entry(
                shape=after.shape,
                label=IDENTITY_REBASED,
                cause=CAUSE_IDENTITY_REBASED,
                before=_item_row(before),
                after=_item_row(after),
                evidence=evidence,
                basis=(
                    "the shape is the same on both sides and its id moved, which "
                    "happens when the number of copies of the shape changes; this is "
                    "not a fix and not a new finding"
                ),
            )
        moved = [
            field_name
            for field_name in self.compared_fields
            if _item_row(before).get(field_name) != _item_row(after).get(field_name)
        ]
        if not moved:
            return Entry(
                shape=after.shape,
                label=UNCHANGED,
                cause=CAUSE_UNCHANGED,
                before=_item_row(before),
                after=_item_row(after),
                evidence=evidence,
                basis="the shape is in both runs and nothing this comparison reads moved",
            )
        if self.identical_inputs:
            self._refuse_entry(CAUSE_ANALYSIS_UNSTABLE)
            return Entry(
                shape=after.shape,
                label=UNVERIFIED,
                cause=CAUSE_ANALYSIS_UNSTABLE,
                before=_item_row(before),
                after=_item_row(after),
                evidence=evidence,
                basis=(
                    "the analyser and the tree are identical on both sides and a field "
                    "moved anyway, which is an instability in the analysis rather than "
                    "a change in the code"
                ),
            )
        if "file" in moved:
            before_file = self.baseline.files.get(before.file)
            after_file = self.current.files.get(after.file)
            same_bytes = (
                before_file is not None
                and after_file is not None
                and before_file.sha256 == after_file.sha256
            )
            cause = CAUSE_FILE_RENAMED if same_bytes else CAUSE_FIELD_CHANGED
            basis = (
                f"the same content is at {after.file} instead of {before.file}"
                if same_bytes
                else f"the finding moved from {before.file} to {after.file}"
            )
        elif moved == ["line"]:
            cause = CAUSE_LINE_MOVED
            basis = f"the finding moved from line {before.line} to line {after.line}"
        else:
            cause = CAUSE_FIELD_CHANGED
            basis = "these fields moved: " + ", ".join(
                f"{name} {_item_row(before).get(name)!r} -> {_item_row(after).get(name)!r}"
                for name in moved
            )
        return Entry(
            shape=after.shape,
            label=CHANGED,
            cause=cause,
            before=_item_row(before),
            after=_item_row(after),
            evidence=evidence,
            basis=basis,
        )

    # -- the comparison --------------------------------------------------

    def run(self) -> list[Entry]:
        before_index = self.baseline.by_shape()
        after_index = self.current.by_shape()
        for shape in sorted(set(before_index) | set(after_index)):
            before = list(before_index.get(shape, []))
            after = list(after_index.get(shape, []))
            after_by_id = {item.identifier: item for item in after}
            used: set[str] = set()
            remaining_before: list[BaselineItem] = []
            for item in before:
                match = after_by_id.get(item.identifier)
                if match is not None and match.identifier not in used:
                    used.add(match.identifier)
                    self.entries.append(self._changed(item, match))
                else:
                    remaining_before.append(item)
            remaining_after = [item for item in after if item.identifier not in used]
            # A shape present on both sides but under different ids: the copies
            # changed in number. Report the pair as a rebased identity, never as
            # one fix and one new finding.
            paired = min(len(remaining_before), len(remaining_after))
            for index in range(paired):
                self.entries.append(self._changed(remaining_before[index], remaining_after[index]))
            for item in remaining_before[paired:]:
                self.entries.append(self._gone(item))
            for item in remaining_after[paired:]:
                self.entries.append(self._appeared(item))
        self._added_files()
        self._changed_pruned_areas()
        self.entries.sort(key=lambda entry: entry.sort_key())
        return self.entries

    # -- what the shape comparison cannot see ------------------------------

    def _added_files(self) -> None:
        """A file the tree gained is a change, even when it produced no shape.

        The comparison above walks shapes, so a file that produced none is invisible
        to it. That silence has two causes and only one of them is honest: a file the
        run read whole and found nothing in is a real "nothing here", and a file
        nothing read is not. Measured on the declared corpus, a literal secret added
        to a file no analyser knows left the delta at the same item count with no
        entry and no refusal, and the only signal was that the tree digest had moved,
        which names nothing.

        So every added file that produced no shape of its own gets a row: `appeared`
        when the run read it whole, and an `unverified` refusal naming the outcome and
        the reason when it did not.
        """

        with_shapes = {item.file for item in self.current.items}
        known_content = {
            outcome.sha256 for outcome in self.baseline.files.values() if outcome.sha256
        }
        for path in sorted(self.current.files):
            if path in self.baseline.files or path in with_shapes:
                continue
            after = self.current.files[path]
            if after.sha256 and after.sha256 in known_content:
                # A copy of content the baseline already holds is an occurrence of it,
                # not something new: the owner's rule is that one content is one
                # finding however many places hold it. `tests/test_v162_baseline_occurrences.py`
                # holds this, and it is why the entry below is for content the
                # baseline has never seen.
                continue
            evidence = {"file": _file_row(after)}
            if after.read_whole:
                self.entries.append(
                    Entry(
                        shape=f"file:{path}",
                        label=APPEARED,
                        cause=CAUSE_FILE_ADDED,
                        after={"file": path, "outcome": after.outcome, "read_as": after.read_as},
                        evidence=evidence,
                        basis=(
                            f"{path} is new in this tree and the run read it whole; it "
                            "carries no shape this comparison reports"
                        ),
                    )
                )
                continue
            self._refuse_entry(CAUSE_COVERAGE_CHANGED)
            self.entries.append(
                Entry(
                    shape=f"file:{path}",
                    label=UNVERIFIED,
                    cause=CAUSE_COVERAGE_CHANGED,
                    after={"file": path, "outcome": after.outcome, "reason": after.reason},
                    evidence=evidence,
                    basis=(
                        f"{path} is new in this tree and this run did not read it: "
                        f"{_absence_reason(after)}, so nothing can say what it holds"
                    ),
                )
            )

    def _changed_pruned_areas(self) -> None:
        """A directory the walk did not enter changed, and nothing read it.

        A pruned directory is outside the file list and outside the tree digest, so a
        file added inside one leaves no trace in either side of the comparison. The
        walk records what each pruned directory held, stat only, and that record is
        the only thing that can see the change. When it moved, the delta says so and
        names the rule that kept the walk out, instead of reporting nothing.
        """

        before = {entry.get("path", ""): entry for entry in self.baseline.pruned_directories()}
        after = {entry.get("path", ""): entry for entry in self.current.pruned_directories()}
        for path in sorted(after):
            now = after[path]
            then = before.get(path)
            if then is not None and (
                then.get("files") == now.get("files") and then.get("digest") == now.get("digest")
            ):
                continue
            if then is None:
                basis = (
                    f"{path} is a directory this walk did not enter ({now.get('reason', '')}), "
                    "and the baseline recorded no such directory: nothing in it was read "
                    "on either side"
                )
            else:
                basis = (
                    f"{path} is a directory neither walk entered ({now.get('reason', '')}), "
                    f"and what it holds changed: {then.get('files')} files then, "
                    f"{now.get('files')} now, so this comparison cannot say what changed "
                    "inside it"
                )
            self._refuse_entry(CAUSE_COVERAGE_CHANGED)
            self.entries.append(
                Entry(
                    shape=f"pruned:{path}",
                    label=UNVERIFIED,
                    cause=CAUSE_COVERAGE_CHANGED,
                    before=dict(then) if then is not None else None,
                    after=dict(now),
                    evidence={"pruned": dict(now)},
                    basis=basis,
                )
            )


def _edit_candidates(entries: Iterable[Entry]) -> list[dict[str, Any]]:
    """Pair one gone and one appeared in one place, and say it is a guess.

    This is a reading aid and nothing else: the two rows it points at stand on
    their own, and the pair is never a verdict about intent.
    """

    gone = [
        entry
        for entry in entries
        if entry.label == GONE and entry.before and entry.before.get("method")
    ]
    appeared = [
        entry
        for entry in entries
        if entry.label == APPEARED and entry.after and entry.after.get("method")
    ]
    candidates: list[dict[str, Any]] = []
    used: set[int] = set()
    for old in gone:
        best: tuple[int, Entry] | None = None
        for new in appeared:
            if id(new) in used:
                continue
            if (new.after or {}).get("file") != (old.before or {}).get("file"):
                continue
            if (new.after or {}).get("method") != (old.before or {}).get("method"):
                continue
            old_line = (old.before or {}).get("line")
            new_line = (new.after or {}).get("line")
            if not isinstance(old_line, int) or not isinstance(new_line, int):
                continue
            distance = abs(new_line - old_line)
            if distance > EDIT_CANDIDATE_LINES:
                continue
            if best is None or distance < best[0]:
                best = (distance, new)
        if best is None:
            continue
        used.add(id(best[1]))
        candidates.append(
            {
                "file": (old.before or {}).get("file"),
                "method": (old.before or {}).get("method"),
                "gone": {"shape": old.shape, "line": (old.before or {}).get("line")},
                "appeared": {"shape": best[1].shape, "line": (best[1].after or {}).get("line")},
                "distance_lines": best[0],
                "note": (
                    "candidate only: one shape left this place and another arrived "
                    "near it. The two rows above stand as they are, and this pairing "
                    "is a guess about an edit, not a finding about one."
                ),
            }
        )
    candidates.sort(key=lambda row: (str(row.get("file") or ""), row.get("gone", {}).get("line") or -1))
    return candidates


def _refuse_if_not_comparable(baseline: Baseline, current: Baseline) -> None:
    if baseline.project and current.project and baseline.project != current.project:
        raise DeltaRefused(
            "different_project",
            f"the baseline is of project {baseline.project!r} and this analysis is of "
            f"{current.project!r}: a delta compares one project with itself",
        )
    baseline_digest = str((baseline.analyser or {}).get("digest") or "")
    current_digest = str((current.analyser or {}).get("digest") or "")
    if baseline_digest and current_digest and baseline_digest != current_digest:
        raise DeltaRefused(
            "analyser_changed",
            f"the baseline was produced by analyser {baseline_digest!r} and this run by "
            f"{current_digest!r}: a comparison may attribute a difference to the code "
            "only when the code that produced both records is the same, and the digest "
            "covers the rules, the adapters and the collector that writes each record",
        )
    # An unrecorded provenance is not the same provenance. Dropping the empty value from the
    # set below would let a record with no source kind pass as though it had been read under
    # the other side's contract, which is the one thing this check exists to prevent.
    missing = [
        side
        for side, snapshot in (("baseline", baseline), ("current", current))
        if not str(snapshot.source_kind or "").strip()
    ]
    if missing:
        raise DeltaRefused(
            "source_kind_missing",
            f"the {', '.join(missing)} record carries no source kind, so the two sides cannot"
            " be shown to have been read under the same contract: an unrecorded provenance is"
            " not the same provenance, and a comparison that assumed it was would attribute a"
            " difference in boundaries to the code",
        )
    kinds = {baseline.source_kind, current.source_kind}
    if len(kinds) > 1:
        raise DeltaRefused(
            "different_source_kind",
            f"the baseline was read under the {baseline.source_kind!r} contract and "
            f"this analysis under {current.source_kind!r}: a plain directory and a "
            "working tree of the same files have different boundaries and different "
            "denominators, so a difference between them is the contract, not the code",
        )
    # The contract version, refused on the same pattern as the source kind and for the
    # same reason: the version names the rules that produced the record, so a record that
    # does not name one cannot be shown to have been read under these rules, and a record
    # that names another was read under a different contract. Either way a difference
    # between the two is the contract, not the code.
    unversioned = [
        side
        for side, snapshot in (("baseline", baseline), ("current", current))
        if not str(snapshot.schema_version or "").strip()
    ]
    if unversioned:
        raise DeltaRefused(
            "schema_version_missing",
            f"the {', '.join(unversioned)} record carries no input-contract version, so the"
            " two sides cannot be shown to have been read under the same rules: an"
            " unrecorded contract is not the same contract, and a comparison that assumed"
            " it was would attribute a difference in the record's shape to the code",
        )
    versions = {baseline.schema_version, current.schema_version}
    if len(versions) > 1:
        raise DeltaRefused(
            "different_schema_version",
            f"the baseline was produced under {baseline.schema_version!r} and this analysis"
            f" under {current.schema_version!r}: the contract defines what the hashes cover"
            " and what the record counts, so a difference between two versions is the"
            " contract, not the code",
        )
    for side, snapshot in (("baseline", baseline), ("current", current)):
        if not snapshot.limits.get("run_complete", True):
            raise DeltaRefused(
                "incomplete_run",
                f"the {side} run did not complete, so it cannot be one side of a "
                "comparison: a failed or resumed run is not a snapshot of the tree",
            )


@dataclass
class Delta:
    baseline: dict[str, Any]
    current: dict[str, Any]
    attribution: str
    compared_fields: tuple[str, ...]
    entries: list[Entry]
    groups: dict[str, Any]
    counts: dict[str, Any]
    coverage: dict[str, Any]
    refusals: dict[str, Any]
    headline: dict[str, Any]
    schema: str = SCHEMA
    created_at: str = ""

    def body(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "baseline": self.baseline,
            "current": self.current,
            "attribution": self.attribution,
            "compared_fields": list(self.compared_fields),
            "counts": self.counts,
            "coverage": self.coverage,
            "refusals": self.refusals,
            "headline": self.headline,
            "entries": [entry.as_dict() for entry in self.entries],
            "groups": self.groups,
        }

    @property
    def id(self) -> str:
        return _digest(self.body())

    def document(self) -> dict[str, Any]:
        document = self.body()
        document["created_at"] = self.created_at or utc_now()
        document["delta_id"] = self.id
        return document


def compare(baseline: Baseline, current: Baseline) -> Delta:
    """Compare two baselines, refusing the comparisons this tool will not make."""

    _refuse_if_not_comparable(baseline, current)
    comparison = _Comparison(baseline, current)
    entries = comparison.run()

    label_counts = {label: 0 for label in LABELS}
    cause_counts: dict[str, int] = {}
    for entry in entries:
        label_counts[entry.label] = label_counts.get(entry.label, 0) + 1
        cause_counts[entry.cause] = cause_counts.get(entry.cause, 0) + 1

    partial = not (baseline.complete and current.complete)
    claims = sum(label_counts.get(label, 0) for label in CLAIM_LABELS)
    headline = {
        "partial": partial,
        "attribution": comparison.attribution,
        "shapes_compared": len(set(baseline.by_shape()) | set(current.by_shape())),
        "claims_about_the_code": claims if comparison.attribution == ATTRIBUTION_SOURCE else 0,
        "labels": dict(label_counts),
        "note": (
            "this comparison is partial: at least one side did not read every file it "
            "listed, whole, so a shape that is missing may be missing because nothing "
            "looked for it"
            if partial
            else "both sides read every file they listed, whole"
        ),
    }

    return Delta(
        baseline=baseline.summary(),
        current=current.summary(),
        attribution=comparison.attribution,
        compared_fields=comparison.compared_fields,
        entries=entries,
        groups={"edit_candidates": _edit_candidates(entries)},
        counts={"labels": label_counts, "causes": dict(sorted(cause_counts.items()))},
        coverage={
            "baseline": dict(baseline.coverage),
            "current": dict(current.coverage),
            "baseline_complete": baseline.complete,
            "current_complete": current.complete,
        },
        refusals={
            "fired": dict(sorted(comparison.refused.items())),
            "total": sum(comparison.refused.values()),
            "note": (
                "each count is a shape this comparison declined to call new, gone or "
                "changed, and the entry beside it carries the reason"
            ),
        },
        headline=headline,
    )
