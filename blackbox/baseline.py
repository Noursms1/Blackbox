"""One analysis, frozen: the analyser, the tree, the items, and what was not read.

A baseline answers two questions about a moment: what did this analyser find in
this tree, and what did it not read? It is the second question that makes a delta
honest, because a finding that is absent from a file nobody read is not a fixed
finding.

Three parts, and nothing else, because a delta can attribute a difference to the
code only when it knows the other two:

- the analyser: version, identity scheme, adapters, a digest of the rule and
  adapter sources, and the input budget, as one ``analyser_digest``;
- the tree: ``tree_digest`` over the files this analysis listed, as sorted
  (path, sha256) pairs - the construction ``blackbox.record.project_digest``
  already uses, over the analysed set rather than the directory;
- the items and the files: every finding's shape and id beside its place, and
  every file's outcome beside whether it was read whole.

A baseline is immutable. ``load`` verifies the id against the body it carries,
so a baseline edited by hand is refused rather than compared, and there is no
update path at all: a wrong baseline is replaced by a new one under a new name.

The item set is one collection with one id space. ``from_tree`` takes the
ledger's collected findings, where ``unique_or_raise`` already guarantees one id
per item. ``from_report`` takes the report's finding rows, which carry the shape
the report computed; a row without a shape cannot be grouped and is counted in
``limits['items_without_shape']`` rather than silently dropped.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from blackbox.analysis_identity import AnalyserIdentity, describe
from blackbox.fileoutcome import (
    READ_AS_TEXT,
    ANALYSED,
    classify,
    DISCOVERY_ONLY,
    NOT_ANALYSED,
    REASON_ANALYSIS_ERROR,
    REASON_BINARY,
    REASON_UNKNOWN_LANGUAGE,
    REASON_UNREADABLE,
    FileOutcome,
)

SCHEMA = "blackbox.baseline.v1"


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()[:16]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class BaselineItem:
    """One finding, as the baseline remembers it."""

    shape: str
    identifier: str
    identity_status: str = "unique"
    identity_occurrences: int = 1
    reason_code: str = ""
    title: str = ""
    severity: str = ""
    file: str = ""
    line: int | None = None
    method: str = ""
    excerpt: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "shape": self.shape,
            "id": self.identifier,
            "identity_status": self.identity_status,
            "identity_occurrences": self.identity_occurrences,
            "reason_code": self.reason_code,
            "title": self.title,
            "severity": self.severity,
            "file": self.file,
            "line": self.line,
            "method": self.method,
            "excerpt": self.excerpt,
        }

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> "BaselineItem":
        line = row.get("line")
        return cls(
            shape=str(row.get("shape") or ""),
            identifier=str(row.get("id") or ""),
            identity_status=str(row.get("identity_status") or "unique"),
            identity_occurrences=int(row.get("identity_occurrences") or 1),
            reason_code=str(row.get("reason_code") or ""),
            title=str(row.get("title") or ""),
            severity=str(row.get("severity") or ""),
            file=str(row.get("file") or ""),
            line=int(line) if isinstance(line, int) else None,
            method=str(row.get("method") or ""),
            excerpt=str(row.get("excerpt") or ""),
        )

    def sort_key(self) -> tuple[Any, ...]:
        return (self.file, self.line if self.line is not None else -1, self.shape)


@dataclass
class Baseline:
    project: str
    source: str
    tree_digest: str
    analyser: dict[str, Any]
    files: dict[str, FileOutcome]
    items: list[BaselineItem]
    coverage: dict[str, Any] = field(default_factory=dict)
    #: Which input contract this snapshot was taken under: ``working_tree`` or
    #: ``directory``. Two snapshots of the same files taken under different contracts
    #: are not comparable, because their denominators and their boundaries differ by
    #: design, so the kind travels with the baseline and a delta refuses across it.
    source_kind: str = ""
    #: The input contract this snapshot was produced under, as the manifest records it -
    #: ``input-manifest/2`` today. It travels with the baseline for the same reason the
    #: source kind does: two records produced under different contracts carry values that
    #: are not comparable, and a comparison refuses a missing one or a different one by
    #: name rather than attributing the difference to the code. Empty on a record written
    #: before the field existed, which is refused where it matters, at the comparison.
    schema_version: str = ""
    limits: dict[str, Any] = field(default_factory=dict)
    name: str = ""
    scheme: str = SCHEMA
    created_at: str = ""
    # Where this snapshot was taken, when it was taken in this process. It is not
    # part of the body and not part of the id: a path is where a tree happened to
    # be, and a baseline that hashed its own location could not be compared with
    # one taken from a copy. A baseline read from a document has no root, because
    # the tree it describes is not here to be read.
    root: str = ""

    # -- identity ---------------------------------------------------------

    def body(self) -> dict[str, Any]:
        """Everything the id covers. The timestamp is deliberately outside it."""

        document = {
            "schema": self.scheme,
            "name": self.name,
            "project": self.project,
            "source": self.source,
            "source_kind": self.source_kind,
            "tree_digest": self.tree_digest,
            "analyser": self.analyser,
            "files": [self.files[path].as_dict() for path in sorted(self.files)],
            "items": [item.as_dict() for item in sorted(self.items, key=lambda i: i.sort_key())],
            "coverage": self.coverage,
            "limits": self.limits,
        }
        # The contract version enters the id when it is recorded, and not when it is not.
        # A baseline written before the field existed carries no key, and folding an empty
        # one in would make that record's own id stop matching its body - a stored baseline
        # accused of being edited when what happened is that a field was added to the shape.
        # Its absence is refused where it matters, at the comparison, as
        # `schema_version_missing`; a record that does carry a version is covered by its id
        # like every other field, so editing it is the tampering the id already catches.
        if self.schema_version:
            document["schema_version"] = self.schema_version
        return document

    @property
    def id(self) -> str:
        return _digest(self.body())

    def document(self) -> dict[str, Any]:
        document = self.body()
        document["created_at"] = self.created_at or utc_now()
        document["baseline_id"] = self.id
        return document

    @classmethod
    def load(cls, document: Mapping[str, Any]) -> "Baseline":
        """Read a baseline, and refuse one whose id does not match its body."""

        declared = str(document.get("baseline_id") or "")
        baseline = cls(
            project=str(document.get("project") or ""),
            source=str(document.get("source") or ""),
            tree_digest=str(document.get("tree_digest") or ""),
            analyser=dict(document.get("analyser") or {}),
            files={
                str(row.get("path") or ""): FileOutcome.from_dict(row)
                for row in document.get("files") or []
            },
            items=[BaselineItem.from_dict(row) for row in document.get("items") or []],
            coverage=dict(document.get("coverage") or {}),
            source_kind=str(document.get("source_kind") or ""),
            schema_version=str(document.get("schema_version") or ""),
            limits=dict(document.get("limits") or {}),
            name=str(document.get("name") or ""),
            scheme=str(document.get("schema") or SCHEMA),
            created_at=str(document.get("created_at") or ""),
        )
        if baseline.scheme != SCHEMA:
            raise ValueError(f"unknown baseline schema: {baseline.scheme}")
        if declared and declared != baseline.id:
            raise ValueError(
                "baseline_id does not match the body it was read with: the baseline "
                "was edited after it was taken"
            )
        return baseline

    # -- indexes ----------------------------------------------------------

    def by_shape(self) -> dict[str, list[BaselineItem]]:
        index: dict[str, list[BaselineItem]] = {}
        for item in self.items:
            if not item.shape:
                continue
            index.setdefault(item.shape, []).append(item)
        for members in index.values():
            members.sort(key=lambda item: item.sort_key())
        return index

    def paths(self) -> set[str]:
        return set(self.files)

    @property
    def analyser_digest(self) -> str:
        return str((self.analyser or {}).get("digest") or "")

    def pruned_directories(self) -> list[dict[str, str]]:
        """The directories the walk did not enter, with the rule that stopped it.

        A pruned directory is a place this analysis has no record of. Without it
        a comparison cannot tell a file that was removed from a file that moved
        into a directory nothing looked at.
        """

        walk = self.limits.get("walk") or {}
        return [dict(entry) for entry in walk.get("pruned") or []]

    @property
    def root_path(self) -> Path | None:
        """The tree this snapshot was taken from, when it is still in this process."""

        return Path(self.root) if self.root else None

    @property
    def complete(self) -> bool:
        """Whether this run read everything it listed, whole.

        A run that did not is still a valid baseline - its gaps are recorded -
        but no delta may present a comparison against it as complete.
        """

        if not self.limits.get("run_complete", True):
            return False
        return not (
            self.coverage.get("not_analysed")
            or self.coverage.get("partial")
            or self.coverage.get("truncated")
        )

    def summary(self) -> dict[str, Any]:
        return {
            "baseline_id": self.id,
            "name": self.name,
            "project": self.project,
            "source": self.source,
            "tree_digest": self.tree_digest,
            "analyser_digest": self.analyser_digest,
            "items": len(self.items),
            # The count is one per content, so a tree with copies holds fewer items
            # than it has locations. The number that was folded in is printed beside
            # it: a count that got smaller without saying why is the failure mode.
            "items_at_a_second_location": int(self.limits.get("items_at_a_second_location") or 0),
            "files": len(self.files),
            "complete": self.complete,
            "walk": {"pruned": self.pruned_directories()},
            "coverage": dict(self.coverage),
        }


def _coverage_of(files: Mapping[str, FileOutcome], items: Iterable[BaselineItem]) -> dict[str, Any]:
    reasons: dict[str, int] = {}
    read_as: dict[str, int] = {}
    counts = {ANALYSED: 0, DISCOVERY_ONLY: 0, NOT_ANALYSED: 0}
    partial = truncated = 0
    for outcome in files.values():
        counts[outcome.outcome] = counts.get(outcome.outcome, 0) + 1
        if outcome.reason:
            reasons[outcome.reason] = reasons.get(outcome.reason, 0) + 1
        if outcome.read_as:
            read_as[outcome.read_as] = read_as.get(outcome.read_as, 0) + 1
        partial += 1 if outcome.partial else 0
        truncated += 1 if outcome.truncated else 0
    return {
        "files_total": len(files),
        "analysed": counts.get(ANALYSED, 0),
        "discovery_only": counts.get(DISCOVERY_ONLY, 0),
        "not_analysed": counts.get(NOT_ANALYSED, 0),
        "partial": partial,
        "truncated": truncated,
        "reasons": dict(sorted(reasons.items())),
        # What read the files no language analyser reads, so a reader can see that
        # `not_analysed` is not the same as `nothing read it`.
        "read_as": dict(sorted(read_as.items())),
        "items": len(list(items)),
    }


def _tree_digest(files: Mapping[str, FileOutcome]) -> str:
    pairs = [(path, files[path].sha256) for path in sorted(files)]
    return _digest(pairs)


def _item_from_finding(finding: Any) -> BaselineItem:
    severity = getattr(finding, "severity", None)
    line = getattr(finding, "line", None)
    reason_code = getattr(finding, "reason_code", "")
    return BaselineItem(
        shape=str(getattr(finding, "identity_shape", "") or ""),
        identifier=str(getattr(finding, "fingerprint", "") or ""),
        identity_status=str(getattr(finding, "identity_status", "unique") or "unique"),
        identity_occurrences=int(getattr(finding, "identity_occurrences", 1) or 1),
        reason_code=str(getattr(reason_code, "value", reason_code) or ""),
        title=str(getattr(finding, "title", "") or ""),
        severity="" if severity is None else str(severity),
        file=str(getattr(finding, "file_path", "") or ""),
        line=line if isinstance(line, int) else None,
        method=str(getattr(finding, "method", "") or ""),
        excerpt=str(getattr(finding, "excerpt", "") or ""),
    )


def _one_item_per_content(
    items: list[BaselineItem], files: Mapping[str, FileOutcome]
) -> tuple[list[BaselineItem], int]:
    """Keep one item per content, at its first location.

    A symlink and a byte-identical copy are one content at a second path. The
    report marks the finding at a second path with ``occurrence_of``; a baseline
    built from a tree has to reach the same answer without the report, so it
    groups the outcomes by content hash and keeps the item at the first path in
    sorted order - the same rule, and the same first path, the report uses. Two
    items for one content is what makes the next delta compare one thing with
    itself and call the difference a change.
    """
    by_content: dict[str, list[str]] = {}
    for path, outcome in files.items():
        if outcome.sha256:
            by_content.setdefault(outcome.sha256, []).append(path)
    second: dict[str, str] = {}
    for paths in by_content.values():
        if len(paths) < 2:
            continue
        first = sorted(paths)[0]
        for path in paths:
            if path != first:
                second[path] = first
    kept = [item for item in items if item.file not in second]
    return kept, len(items) - len(kept)


def _source_kind_of(root: Path) -> str:
    """Which input contract a tree is read under, for a comparison to check.

    A plain directory and a working tree of the same files are two contracts, not two
    spellings of one: their boundaries and denominators differ by design, so a delta
    refuses across them rather than reporting a difference. The answer comes from the
    same function the manifest uses, so the two cannot disagree about a path.
    """

    from blackbox.input_manifest import InputContractError, _source_kind

    try:
        kind, _ = _source_kind(str(root))
    except InputContractError:
        return "unsupported"
    return kind


def _contract_version() -> str:
    """The contract version a baseline produced here was produced under.

    A tree analysed by this process was read under the contract this code implements, so
    the version is the one the manifest module defines - imported from it rather than
    copied, so the two cannot disagree about which rules produced the record.
    """

    from blackbox.input_manifest import SCHEMA_VERSION

    return SCHEMA_VERSION


def from_tree(
    path: Path | str,
    *,
    project: str = "",
    name: str = "",
    analyser: AnalyserIdentity | None = None,
) -> Baseline:
    """Analyse a tree and freeze the result.

    The analysis is the ledger's own collector, so an id here is the id of the
    row the ledger tracks: a delta and a ledger item cannot disagree about which
    finding they mean.
    """

    root = Path(path).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"project path is not a directory: {root}")
    from blackbox.ledger.engine import collect_with_outcomes

    collection = collect_with_outcomes(root)
    items = [_item_from_finding(finding) for finding in collection.findings]
    files = dict(collection.outcomes)
    items, second_locations = _one_item_per_content(items, files)
    identity = analyser or describe()
    baseline = Baseline(
        project=project or root.name,
        source="tree",
        source_kind=_source_kind_of(root),
        schema_version=_contract_version(),
        tree_digest=_tree_digest(files),
        analyser=identity.as_dict(),
        files=files,
        items=items,
        coverage=_coverage_of(files, items),
        limits={
            "run_complete": True,
            "excerpts": True,
            "severity_kind": "index",
            "items_without_shape": sum(1 for item in items if not item.shape),
            "unmapped_findings": collection.unmapped,
            # Findings at a second location of a content that already has an
            # item: kept out of the items, so a delta cannot compare one content
            # with itself.
            "items_at_a_second_location": second_locations,
            "walk": {"pruned": list(collection.pruned)},
        },
        name=name,
        root=str(root),
    )
    return baseline


def from_report(
    document: Mapping[str, Any],
    *,
    project: str = "",
    name: str = "",
    analyser: AnalyserIdentity | None = None,
) -> Baseline:
    """Freeze a ``report.json`` that was produced by a run whose ledger was not used.

    A report row carries the shape the report computed, so the items are
    comparable with a tree baseline of the same analyser. It does not carry the
    excerpt or the enclosing method, and the baseline says so in ``limits``
    rather than inventing them.
    """

    files: dict[str, FileOutcome] = {}
    errors = {str(row.get("path") or "") for row in document.get("analysis_errors") or []}
    unreadable = {str(row.get("path") or "") for row in document.get("unreadable_files") or []}
    truncated = {str(row.get("path") or "") for row in document.get("truncated_files") or []}

    for row in document.get("files") or []:
        path = str(row.get("path") or "")
        if not path:
            continue
        language = str(row.get("language") or "")
        maturity = str(row.get("maturity") or "")
        binary = bool(row.get("binary"))
        outcome, reason = classify(
            binary=binary,
            language=language,
            maturity=maturity,
            unreadable=path in unreadable,
            errored=path in errors,
        )
        files[path] = FileOutcome(
            path=path,
            sha256=str(row.get("sha256") or ""),
            language=language,
            maturity=maturity,
            outcome=outcome,
            reason=reason,
            partial=path in errors,
            truncated=path in truncated,
        )

    items: list[BaselineItem] = []
    without_shape = 0
    second_locations = 0
    for row in document.get("findings") or []:
        if row.get("occurrence_of"):
            # the report already says this finding is a second location of a
            # content another finding holds; one item per content, not per path
            second_locations += 1
            continue
        shape = str(row.get("fingerprint") or "")
        if not shape:
            without_shape += 1
            continue
        line = row.get("line")
        items.append(
            BaselineItem(
                shape=shape,
                identifier=str(row.get("stable_id") or shape),
                identity_status=str(row.get("identity_status") or "unique"),
                identity_occurrences=int(row.get("identity_occurrences") or 1),
                reason_code=str(row.get("category") or row.get("source") or ""),
                title=str(row.get("title") or ""),
                severity=str(row.get("severity") or ""),
                file=str(row.get("file") or ""),
                line=line if isinstance(line, int) else None,
            )
        )
    for item in items:
        if item.file in files:
            files[item.file].findings += 1
            if files[item.file].outcome == NOT_ANALYSED:
                # The report holds a finding in this file, so something read it. What
                # the detector called the language is a separate fact from what was
                # read, and the row's own finding is the evidence for the read.
                files[item.file].read_as = READ_AS_TEXT

    contract = (document.get("coverage") or {}).get("input_contract") or {}
    product = str((document.get("product") or {}).get("version") or "")
    identity = analyser or describe()
    if product and identity.product != product:
        # A report from another engine is compared only with that engine's own
        # description: the digest must describe the analyser that produced it.
        raise ValueError(
            f"report was produced by BLACKBOX {product}, this process is {identity.product}: "
            "describe the analyser that produced the report before taking a baseline from it"
        )
    baseline = Baseline(
        project=project or str((document.get("analysis") or {}).get("project_path") or "") or "",
        source="report",
        tree_digest=_tree_digest(files),
        analyser=identity.as_dict(),
        files=files,
        items=items,
        coverage=_coverage_of(files, items),
        limits={
            "run_complete": True,
            "excerpts": False,
            "severity_kind": "label",
            "items_without_shape": without_shape,
            "items_at_a_second_location": second_locations,
        },
        # The report says which contract produced it; a report written before the field
        # existed says nothing, and the comparison refuses it rather than assuming the
        # current version, which would compare two records as though they shared rules
        # only one of them was produced under.
        schema_version=str(contract.get("schema_version") or ""),
        name=name,
    )
    return baseline
