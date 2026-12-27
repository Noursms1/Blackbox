"""Where every number in the report comes from, in four states rather than two.

A number in this report is a claim with a source, not a fact about a system. The
source is one of four things, and the pair that matters most is the last two:

- ``measured_this_run`` - computed in this run, from the tree in front of the
  engine. The entry records the manifest hash of the inputs, the commit the tree
  claims when it is a checkout, whether that tree was dirty, the engine's version
  and commit, and when the measurement was taken;
- ``carried_verified`` - a number that was not computed in this run and comes
  from a corpus outside this repository, whose tree, commit, date and config are
  recorded and still match the engine printing it;
- ``unverified`` - provenance missing, or a re-measurement that did not complete.
  The current number is not printed at all; the reason is printed instead, and
  an older measurement, when one exists, is isolated in ``last_measurement``
  with its own date and tree;
- ``stale`` - a measurement that was valid on a tree, an engine or a config, and
  then one of those changed. It is known to be old, which is a different
  judgement from unknown, so it keeps its value and names what moved.

``stale`` never collapses into ``unverified``. A stale number has a value, a
date and the change that invalidated it; an unverified one has no value and the
name of what is missing. A reader who cannot tell those apart will either
distrust a number that is merely old or trust one that rests on nothing.

Two rules follow from the owner's statement of this contract, and both are held
by ``tests/test_v189_provenance_contract.py``:

- a date is not an expiry. What invalidates a measurement is a change in the
  tree, the engine or the config, and nothing else. ``valid_until`` belongs to
  owner facts and to external facts, which have their own dates, and it is
  refused on a measurement;
- the provenance is written once. Tree, commit and date are not repeated beside
  every number: the report carries one block, and every number references it by
  ``provenance_id`` with its numerator, denominator and unit beside the id.

The cost, stated rather than hidden: the block is a second document about the
report, so a consumer that ignores it sees the numbers and not their state. The
writers in ``blackbox.reports`` and ``blackbox.export`` refuse to write a report
whose numbers do not resolve, which is what keeps that cost from becoming a
silent one.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

SCHEME = "blackbox.provenance-1"
ID_PREFIX = "PB-"

STATES = ("measured_this_run", "carried_verified", "unverified", "stale")

STATE_MEANINGS: dict[str, str] = {
    "measured_this_run": (
        "computed in this run from the tree in front of the engine; the entry "
        "records the manifest hash of the inputs, the tree's commit when it has "
        "one, whether it was dirty, the engine's version and commit, and the date"
    ),
    "carried_verified": (
        "not computed in this run: a number from a corpus outside this repository "
        "whose tree, commit, date and config are recorded and still match the "
        "engine printing it"
    ),
    "unverified": (
        "provenance missing, or a re-measurement that did not complete; no current "
        "value is printed, only the reason, and an older measurement stays in "
        "last_measurement with its own date and tree"
    ),
    "stale": (
        "valid on a tree, engine or config, and one of those has changed since; the "
        "number is known to be old and names what moved"
    ),
}

# The reasons a number can be unverified. Each one names a fact that is missing
# rather than a judgement, so a reader can go and record it.
REASONS: dict[str, str] = {
    "corpus_commit_not_recorded": (
        "the corpus tree's commit was never recorded, so the number cannot be tied "
        "to the tree it was measured on"
    ),
    "remeasurement_incomplete": (
        "a re-measurement was attempted and did not complete, so there is no current "
        "figure and none is substituted for the old one"
    ),
    "engine_commit_not_recorded": (
        "the engine commit that produced the number was not recorded, so a reader "
        "cannot tell whether the running engine is the one that measured it"
    ),
    "measurement_date_not_recorded": (
        "the date the number was measured was not recorded"
    ),
    "config_not_recorded": (
        "the configuration the measurement ran under was not recorded, so two runs "
        "cannot be told apart"
    ),
    "engine_moved_since_scan": (
        "the scan that produced this item recorded the engine commit that measured "
        "it, and the engine has moved since; a ledger item carries no per-family "
        "digest, so whether the analyser itself changed is the report's comparison "
        "and not this row's"
    ),
    "scan_provenance_not_recorded": (
        "the scan that produced this item recorded neither the engine commit nor the "
        "tree manifest, so the item cannot claim a measurement"
    ),
}

INVALIDATORS = ("tree", "engine", "config")

SOURCE_FIELDS = (
    "tree",
    "digests",
    "manifest_sha256",
    "commit",
    "commit_manifest_sha256",
    "dirty",
    "vcs",
    "engine_version",
    "engine_commit",
    "measured_at",
    "config",
)

ENTRY_FIELDS = (
    "provenance_id",
    "state",
    "subject",
    "source",
    "reasons",
    "invalidated_by",
    "last_measurement",
    "engine_moved",
    "note",
)

ROW_FIELDS = ("key", "provenance_id", "numerator", "denominator", "unit")


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _digest(value: Any, length: int = 16) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()[:length]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def manifest(files: Iterable[Mapping[str, Any]]) -> str:
    """A hash of the inputs a report was computed from.

    Sorted ``(path, sha256)`` pairs over the files the analysis listed, which is
    the construction ``blackbox.record.project_digest`` uses and the one the
    baseline's ``tree_digest`` uses. Paths are relative to the analysed root, so
    the same tree measured in two directories has the same manifest.
    """

    entries = sorted(
        (str(item.get("path") or ""), str(item.get("sha256") or "")) for item in files
    )
    return hashlib.sha256(_canonical(entries).encode("utf-8")).hexdigest()


def _home() -> Path:
    env = os.environ.get("BLACKBOX_HOME")
    if env:
        return Path(env)
    return Path.home() / ".blackbox"


def tree_identity(root: Path, files: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """What the tree was, as far as the tree itself can say.

    The manifest is computed here; the commit and the dirty state come from git
    when the tree is a checkout. A tree that is not a checkout records ``vcs:
    "none"`` and no commit, because a directory has no history to be dirty
    against - and a null commit is not a missing fact there, it is the fact.
    """

    body: dict[str, Any] = {
        "manifest_sha256": manifest(files),
        "vcs": "none",
        "commit": None,
        "commit_manifest_sha256": None,
        "dirty": None,
    }
    if not (Path(root) / ".git").exists():
        return body

    body["vcs"] = "git"
    commit = _git(Path(root), ["rev-parse", "HEAD"])
    status = _git(Path(root), ["status", "--porcelain"])
    if commit is None or status is None:
        # A checkout whose git will not answer records that it could not answer,
        # rather than a commit it did not read.
        return body
    body["commit"] = commit or None
    body["dirty"] = bool(status.strip())
    if not body["dirty"]:
        # A clean tree is the commit's tree, so the manifest of one is the
        # manifest of the other. A dirty one has no commit manifest: the files
        # in front of the engine are not the files the commit holds.
        body["commit_manifest_sha256"] = body["manifest_sha256"]
    return body


def _git(root: Path, args: Sequence[str]) -> str | None:
    """Ask git a question about a tree, and return None when it cannot answer."""

    try:
        from blackbox.repo.gitrunner import GitError, run_git

        result = run_git(["-C", str(root), *args], home=_home(), timeout=60)
    except Exception:  # noqa: BLE001 - a git that is absent or unhappy is not a commit
        return None
    text = (result.stdout or "").strip()
    return text if text else ""


def engine_identity() -> tuple[str, str]:
    """The engine that is printing, as (version, commit).

    The commit is resolved in four places, in order, because the engine runs in
    four shapes: a checkout, a distribution installed from git, a release with
    the commit stamped into it, and an environment that states it. A build that
    can name none of them gets an empty commit, and its numbers are ``unverified``
    rather than measured - which is the contract doing its job, not a failure of
    the analysis.
    """

    from blackbox import __version__

    for name in ("BLACKBOX_ENGINE_COMMIT", "GIT_COMMIT"):
        value = os.environ.get(name, "").strip()
        if value:
            return __version__, value

    try:
        from blackbox._build import ENGINE_COMMIT  # type: ignore[attr-defined]

        if ENGINE_COMMIT:
            return __version__, str(ENGINE_COMMIT)
    except Exception:  # noqa: BLE001 - the stamp is optional
        pass

    package_root = Path(__file__).resolve().parent.parent
    if (package_root / ".git").exists():
        commit = _git(package_root, ["rev-parse", "HEAD"])
        if commit:
            return __version__, commit

    try:
        from importlib.metadata import distribution

        raw = distribution("blackbox-engineering").read_text("direct_url.json")
        if raw:
            commit = (json.loads(raw).get("vcs_info") or {}).get("commit_id") or ""
            if commit:
                return __version__, str(commit)
    except Exception:  # noqa: BLE001 - not installed from a VCS
        pass

    return __version__, ""


def _source(**kwargs: Any) -> dict[str, Any]:
    body = {name: kwargs.get(name) for name in SOURCE_FIELDS}
    return body


def _entry(
    state: str,
    *,
    subject: str,
    source: Mapping[str, Any],
    reasons: Sequence[str] = (),
    invalidated_by: Sequence[Mapping[str, Any]] = (),
    last_measurement: Mapping[str, Any] | None = None,
    engine_moved: Mapping[str, Any] | None = None,
    note: str = "",
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "state": state,
        "subject": subject,
        "source": {name: source.get(name) for name in SOURCE_FIELDS},
        "reasons": list(reasons),
        "invalidated_by": [dict(item) for item in invalidated_by],
        "last_measurement": dict(last_measurement) if last_measurement else None,
        # An engine commit that moved while the analyser digest did not is
        # recorded here: it is information about the record, not a reason to
        # distrust the number, and it is deliberately not an invalidator.
        "engine_moved": dict(engine_moved) if engine_moved else None,
        "note": note,
    }
    return {"provenance_id": ID_PREFIX + _digest(body), **body}


def measure(*, subject: str, source: Mapping[str, Any]) -> dict[str, Any]:
    """A number this run computed, with the source it was computed from."""

    return _entry("measured_this_run", subject=subject, source=source)


def carried(
    *,
    subject: str,
    tree: str,
    commit: str | None,
    measured_at: str | None,
    engine_version: str | None,
    engine_commit: str | None,
    config: Mapping[str, Any] | None,
    digests: Mapping[str, Any] | None = None,
    note: str = "",
) -> dict[str, Any]:
    """A number carried from an outside corpus, downgraded when a fact is missing.

    The downgrade is the point: a carried number with no commit is not a
    verified number with an unknown commit, it is an unverified one. It keeps no
    current value, and the record that was there stays in ``last_measurement``
    rather than being deleted.
    """

    missing: list[str] = []
    if not tree:
        missing.append("corpus_commit_not_recorded")
    if not commit:
        missing.append("corpus_commit_not_recorded")
    if not measured_at:
        missing.append("measurement_date_not_recorded")
    if not engine_commit or not engine_version:
        missing.append("engine_commit_not_recorded")
    if not config:
        missing.append("config_not_recorded")
    source = _source(
        tree=tree,
        digests=dict(digests) if digests else None,
        commit=commit,
        engine_version=engine_version,
        engine_commit=engine_commit,
        measured_at=measured_at,
        config=dict(config) if config else None,
    )
    if missing:
        seen: list[str] = []
        for reason in missing:
            if reason not in seen:
                seen.append(reason)
        return _entry(
            "unverified",
            subject=subject,
            source=source,
            reasons=seen,
            note=note,
        )
    return _entry("carried_verified", subject=subject, source=source, note=note)


def stale(
    entry: Mapping[str, Any],
    *,
    invalidated_by: Sequence[Mapping[str, Any]],
    engine_moved: Mapping[str, Any] | None = None,
    note: str = "",
) -> dict[str, Any]:
    """The same number, after something it rested on moved.

    The entry keeps its source, because that is still where the number came from,
    and gains the change that ended it. It is not rewritten as unverified: a
    reader is entitled to know that a number was measured and has aged, which is
    not the same as knowing nothing about it.
    """

    return _entry(
        "stale",
        subject=str(entry.get("subject") or ""),
        source=entry.get("source") or {},
        invalidated_by=invalidated_by,
        engine_moved=engine_moved,
        note=note or str(entry.get("note") or ""),
    )


def unverified(
    *,
    subject: str,
    reasons: Sequence[str],
    source: Mapping[str, Any] | None = None,
    last_measurement: Mapping[str, Any] | None = None,
    note: str = "",
) -> dict[str, Any]:
    return _entry(
        "unverified",
        subject=subject,
        source=source or {},
        reasons=reasons,
        last_measurement=last_measurement,
        note=note,
    )


def validate_entry(entry: Mapping[str, Any]) -> list[str]:
    """Every way one entry can be wrong, as a list of sentences."""

    problems: list[str] = []
    name = str(entry.get("provenance_id") or "<no id>")
    unknown = sorted(set(entry) - set(ENTRY_FIELDS))
    if unknown:
        problems.append(f"{name}: unknown field(s) {', '.join(unknown)}")
    if "valid_until" in (entry.get("source") or {}):
        problems.append(
            f"{name}: valid_until is refused on a measurement; a date is not an "
            "expiry, and what invalidates a measurement is a change in the tree, "
            "the engine or the config"
        )
    state = entry.get("state")
    if state not in STATES:
        problems.append(f"{name}: {state!r} is not one of the four states {STATES}")
        return problems

    body = {key: value for key, value in entry.items() if key != "provenance_id"}
    expected = ID_PREFIX + _digest(body)
    if entry.get("provenance_id") != expected:
        problems.append(
            f"{name}: the id does not match the entry it names (expected {expected}); "
            "an entry edited by hand is refused rather than trusted"
        )

    source = entry.get("source") or {}
    for field in source:
        if field not in SOURCE_FIELDS:
            problems.append(f"{name}: unknown source field {field!r}")

    digests = source.get("digests")
    if digests is not None:
        if not isinstance(digests, dict) or not digests:
            problems.append(f"{name}: digests must be a map of family:language to a digest")
        else:
            for key, value in digests.items():
                if not isinstance(value, dict) or not value.get("scheme") or not value.get("digest"):
                    problems.append(
                        f"{name}: the digest for {key!r} carries the algorithm's name and the digest"
                    )

    engine_moved = entry.get("engine_moved")
    if engine_moved is not None:
        if state not in ("carried_verified", "stale"):
            problems.append(f"{name}: only a carried number records an engine that moved")
        for field in ("was", "now"):
            if not str((engine_moved or {}).get(field) or ""):
                problems.append(f"{name}: an engine that moved records {field}")

    reasons = list(entry.get("reasons") or [])
    invalidated = list(entry.get("invalidated_by") or [])
    if state == "unverified":
        if not reasons:
            problems.append(f"{name}: an unverified entry must name the reason it is unverified")
        for reason in reasons:
            if reason not in REASONS:
                problems.append(f"{name}: unknown reason {reason!r}")
        if invalidated:
            problems.append(f"{name}: an unverified entry is not stale; it carries no invalidator")
    elif reasons:
        problems.append(f"{name}: only an unverified entry carries reasons, and this one is {state}")

    if state == "stale":
        if not invalidated:
            problems.append(f"{name}: a stale entry must name what invalidated it")
        for item in invalidated:
            what = str((item or {}).get("what") or "")
            if what not in INVALIDATORS:
                problems.append(f"{name}: {what!r} is not a tree, engine or config change")
            if not str((item or {}).get("was") or "") or not str((item or {}).get("now") or ""):
                problems.append(f"{name}: an invalidator must record what it was and what it is now")

    if state == "measured_this_run":
        manifest_hash = str(source.get("manifest_sha256") or "")
        if len(manifest_hash) != 64:
            problems.append(f"{name}: a measured entry records the manifest hash of its inputs")
        for field in ("engine_version", "engine_commit", "measured_at"):
            if not str(source.get(field) or ""):
                problems.append(f"{name}: a measured entry records its {field}")
        vcs = source.get("vcs")
        if vcs not in ("git", "none"):
            problems.append(f"{name}: vcs must be 'git' or 'none', not {vcs!r}")
        commit = source.get("commit")
        dirty = source.get("dirty")
        commit_manifest = source.get("commit_manifest_sha256")
        if vcs == "none":
            if commit is not None or dirty is not None:
                problems.append(f"{name}: a tree that is not a checkout has no commit and no dirty state")
        elif commit is None:
            if dirty is not None:
                problems.append(f"{name}: a dirty state with no commit has nothing to be dirty against")
        elif not isinstance(dirty, bool):
            problems.append(f"{name}: a checkout records whether it was dirty")
        elif dirty is False:
            if commit_manifest != manifest_hash:
                problems.append(
                    f"{name}: the entry says the tree was clean at {commit}, but the "
                    "manifest of the files it measured is not the manifest it recorded "
                    "for that commit; a dirty tree cannot be reported as its commit"
                )
        else:
            if commit_manifest is not None:
                problems.append(
                    f"{name}: the tree was dirty at {commit}, so no manifest can be "
                    "recorded as that commit's manifest"
                )

    if state in ("carried_verified", "stale"):
        for field in ("tree", "commit", "measured_at", "engine_version", "engine_commit"):
            if not str(source.get(field) or ""):
                problems.append(f"{name}: a carried number records its {field}")
        if not source.get("config"):
            problems.append(f"{name}: a carried number records the config it was measured under")
        if state == "carried_verified" and not source.get("digests"):
            problems.append(
                f"{name}: a verified carried number records the analyser digest it was "
                "measured under; the commit alone is not the measurement's identity"
            )
    return problems


def validate_block(block: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    if block.get("scheme") != SCHEME:
        problems.append(f"the block's scheme is {block.get('scheme')!r}, not {SCHEME!r}")
    states = block.get("states") or {}
    for state in STATES:
        if state not in states:
            problems.append(f"the block does not define the state {state!r}")
    entries = list(block.get("entries") or [])
    if not entries:
        problems.append("the block carries no entries")
    seen: dict[str, int] = {}
    for entry in entries:
        problems.extend(validate_entry(entry))
        name = str(entry.get("provenance_id") or "")
        seen[name] = seen.get(name, 0) + 1
    for name, count in seen.items():
        if count > 1:
            problems.append(f"{name}: two entries share one id")
    return problems


def row(
    key: str,
    provenance_id: str,
    *,
    numerator: int | float | None = None,
    denominator: int | float | None = None,
    unit: str = "",
) -> dict[str, Any]:
    return {
        "key": key,
        "provenance_id": provenance_id,
        "numerator": numerator,
        "denominator": denominator,
        "unit": unit,
    }


def resolve(block: Mapping[str, Any], provenance_id: str) -> dict[str, Any] | None:
    for entry in block.get("entries") or []:
        if entry.get("provenance_id") == provenance_id:
            return entry
    return None


def _short(value: str) -> str:
    """A commit or an engine label, shortened for a page, never for the record."""

    if not value or value == "None":
        return ""
    if "@" in value:
        version, commit = value.split("@", 1)
        return f"{version}@{commit[:7]}"
    return value[:7] if len(value) > 12 else value


def describe(block: Mapping[str, Any], provenance_id: str) -> dict[str, Any]:
    """The state of one number, and what to print in place of it when there is none."""

    entry = resolve(block, provenance_id)
    if entry is None:
        return {
            "state": "unverified",
            "reasons": ["provenance_missing"],
            "text": "no provenance entry answers this number",
            "value_allowed": False,
        }
    state = str(entry.get("state") or "")
    reasons = list(entry.get("reasons") or [])
    if state == "unverified":
        text = "; ".join(REASONS.get(reason, reason) for reason in reasons)
    elif state == "stale":
        moves = ", ".join(
            f"{item.get('what')} {_short(str(item.get('was'))) or 'unknown'} -> "
            f"{_short(str(item.get('now'))) or 'unknown'}"
            for item in entry.get("invalidated_by") or []
        )
        text = f"measured {entry.get('source', {}).get('measured_at')}, since changed: {moves}"
    elif state == "carried_verified":
        source = entry.get("source") or {}
        text = (
            f"carried from {source.get('tree')} at {_short(str(source.get('commit')))}, "
            f"measured {source.get('measured_at')}"
        )
    else:
        source = entry.get("source") or {}
        text = (
            f"measured this run against manifest {str(source.get('manifest_sha256'))[:12]}, "
            f"engine {source.get('engine_version')} at {_short(str(source.get('engine_commit')))}, "
            f"{source.get('measured_at')}"
        )
    return {
        "state": state,
        "reasons": reasons,
        "text": text,
        "value_allowed": state != "unverified",
    }


def validate_measurements(
    block: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    *,
    expected: Iterable[str] | None = None,
) -> list[str]:
    """Every way a number can fail to rest on something, as a list of sentences.

    Three of the contract's four locks are here: a number with no entry fails, an
    unverified entry carrying a current value fails, and a number the report
    prints without a row fails when ``expected`` names it.
    """

    problems: list[str] = []
    seen: set[str] = set()
    for item in rows:
        key = str(item.get("key") or "")
        name = str(item.get("provenance_id") or "")
        unknown = sorted(set(item) - set(ROW_FIELDS))
        if unknown:
            problems.append(f"{key}: unknown field(s) {', '.join(unknown)}")
        if not key:
            problems.append("a measurement row carries no key")
            continue
        if key in seen:
            problems.append(f"{key}: two rows for one number")
        seen.add(key)
        entry = resolve(block, name)
        if entry is None:
            problems.append(f"{key}: no provenance entry {name!r} answers this number")
            continue
        state = entry.get("state")
        numerator = item.get("numerator")
        denominator = item.get("denominator")
        if state == "unverified":
            if numerator is not None or denominator is not None:
                problems.append(
                    f"{key}: the entry is unverified, so the number is not printed; "
                    "the reason is, and the value is not carried in the row"
                )
        else:
            if numerator is None:
                problems.append(f"{key}: a {state} number carries its value")
            if denominator is not None and not isinstance(denominator, (int, float)):
                problems.append(f"{key}: the denominator must be a number or null")
        if not str(item.get("unit") or ""):
            problems.append(f"{key}: a number carries its unit")
    if expected is not None:
        for key in expected:
            if key not in seen:
                problems.append(f"{key}: the report prints this number and no provenance row answers it")
    return problems


def numeric_keys(report: Mapping[str, Any]) -> list[str]:
    """Every number the report's summary prints, as measurement keys.

    The summary is where the report's numbers live: the counters in the strip,
    the per-language file counts, and the coverage rate. A number added there
    without a row here is what the first lock catches.
    """

    keys: list[str] = []
    summary = report.get("summary") or {}
    for name, value in summary.items():
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            keys.append(f"summary.{name}")
        elif isinstance(value, dict):
            for child, count in value.items():
                if isinstance(count, bool) or not isinstance(count, (int, float)):
                    continue
                keys.append(f"summary.{name}.{child}")
    coverage = report.get("coverage") or {}
    if coverage:
        keys.append("coverage.files_analysed")
        if coverage.get("coverage_percent") is not None:
            keys.append("coverage.coverage_percent")
    return keys


COUNT_UNITS: dict[str, str] = {
    "total_files": "files",
    "legacy_files": "files",
    "binary_files": "files",
    "unknown_files": "files",
    "dependencies": "dependencies",
    "symbols": "symbols",
    "compatibility_findings": "findings",
    "risks": "risks",
    "unreadable_files": "files",
    "truncated_files": "files",
    "analysis_errors": "errors",
    "graph_nodes": "nodes",
    "graph_edges": "edges",
    "graph_imports": "imports",
    "graph_edges_ambiguous": "edges",
    "call_nodes": "definitions",
    "call_edges": "edges",
    "unresolved_calls": "calls",
    "evidence_items": "items",
    "priority_items": "items",
}


def _unit_for(name: str, value: Any) -> str:
    if name in COUNT_UNITS:
        return COUNT_UNITS[name]
    if name.startswith("languages."):
        return "files"
    if name.startswith("adapter_maturity."):
        return "files"
    return "count"


def summary_rows(report: Mapping[str, Any], provenance_id: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    summary = report.get("summary") or {}
    for name, value in summary.items():
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            rows.append(row(f"summary.{name}", provenance_id, numerator=value, unit=_unit_for(name, value)))
        elif isinstance(value, dict):
            for child, count in value.items():
                if isinstance(count, bool) or not isinstance(count, (int, float)):
                    continue
                rows.append(
                    row(
                        f"summary.{name}.{child}",
                        provenance_id,
                        numerator=count,
                        unit=_unit_for(f"{name}.{child}", count),
                    )
                )
    coverage = report.get("coverage") or {}
    if coverage:
        total = coverage.get("files_total")
        rows.append(
            row(
                "coverage.files_analysed",
                provenance_id,
                numerator=coverage.get("files_analysed"),
                denominator=total,
                unit="files",
            )
        )
        if coverage.get("coverage_percent") is not None:
            rows.append(
                row(
                    "coverage.coverage_percent",
                    provenance_id,
                    numerator=coverage.get("files_analysed"),
                    denominator=total,
                    unit="percent",
                )
            )
    return rows


def document(engine: str, product_version: str, method: str) -> dict[str, Any]:
    return {"engine": engine, "product_version": product_version, "method": method}


def build_block(entries: Sequence[Mapping[str, Any]], *, document_body: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "scheme": SCHEME,
        "states": dict(STATE_MEANINGS),
        "document": dict(document_body),
        "entries": [dict(entry) for entry in entries],
    }


def csv_projection(block: Mapping[str, Any], provenance_id: str) -> dict[str, str]:
    """The two columns a CSV row carries: the id, and the state it resolves to.

    A CSV cell cannot hold the block, so it holds the id and the state the id
    names. A consumer with the report resolves the id; one without it still
    knows whether the number is current.
    """

    info = describe(block, provenance_id)
    return {"provenance_id": provenance_id, "provenance_state": str(info["state"])}


def sarif_properties(block: Mapping[str, Any], provenance_id: str) -> dict[str, Any]:
    """The essential fields for a SARIF result, where an id alone would not resolve."""

    info = describe(block, provenance_id)
    properties: dict[str, Any] = {
        "provenanceId": provenance_id,
        "provenanceState": str(info["state"]),
    }
    if info["reasons"]:
        properties["provenanceReason"] = ",".join(info["reasons"])
    return properties


# The report's own language names, as the call layer names them.
_CALL_GRAPH_LANGUAGES = {
    "Python": "python",
    "Ruby": "ruby",
    "Go": "go",
    "Java": "java",
    "PHP": "php",
}


def _report_digests(report: Mapping[str, Any]) -> dict[str, dict[str, str]]:
    """The digests of the analysers that produced this report's numbers.

    The families are the ones the report prints: coverage, and the call layer for
    each language it actually read. A language the tree does not hold is outside
    the digest, because a number about it was not measured.
    """

    from blackbox import analyser_digest

    languages = sorted(
        {
            _CALL_GRAPH_LANGUAGES[name]
            for name in (report.get("summary") or {}).get("languages") or {}
            if name in _CALL_GRAPH_LANGUAGES
        }
    )
    pairs: dict[str, list[str]] = {"coverage": ["*"]}
    if languages:
        pairs["call_graph"] = languages
    return analyser_digest.summarise(analyser_digest.current_set(pairs))


def attach(
    report: dict[str, Any],
    root: Path | str,
    *,
    now: str | None = None,
    engine: tuple[str, str] | None = None,
    capability_records: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the report's provenance block and the rows that reference it.

    The block is written once, at the end of the analysis, from the report's own
    file list and from the engine's identity. Every number in the summary gets a
    row, and the capability records the engine carries are classified against
    the engine that is printing them.
    """

    from blackbox import __version__

    version, commit = engine if engine is not None else engine_identity()
    measured_at = now or utc_now()
    files = report.get("files") or []
    identity = tree_identity(Path(root), files)
    subject = f"the tree this report analysed ({len(files)} files)"

    digests = _report_digests(report)

    if commit:
        source = _source(
            tree=str(Path(root)),
            digests=digests,
            manifest_sha256=identity["manifest_sha256"],
            commit=identity["commit"],
            commit_manifest_sha256=identity["commit_manifest_sha256"],
            dirty=identity["dirty"],
            vcs=identity["vcs"],
            engine_version=version,
            engine_commit=commit,
            measured_at=measured_at,
        )
        measured = measure(subject=subject, source=source)
    else:
        measured = unverified(
            subject=subject,
            reasons=["engine_commit_not_recorded"],
            source=_source(
                tree=str(Path(root)),
                digests=digests,
                manifest_sha256=identity["manifest_sha256"],
                commit=identity["commit"],
                commit_manifest_sha256=identity["commit_manifest_sha256"],
                dirty=identity["dirty"],
                vcs=identity["vcs"],
                engine_version=version,
                measured_at=measured_at,
            ),
            note=(
                "the engine that produced this report could not name its own commit, "
                "so the numbers are not claimed as a measurement"
            ),
        )

    rows = summary_rows(report, measured["provenance_id"])
    if measured["state"] == "unverified":
        # No value is printed for a number whose provenance is missing, so the
        # rows keep their place and lose their numerator: the reason is in the
        # entry, and the page prints it where the number would have been.
        rows = [
            row(
                str(item["key"]),
                str(item["provenance_id"]),
                denominator=None,
                unit=str(item["unit"]),
            )
            for item in rows
        ]

    from blackbox.capability import classify_all

    capability_entries, capability_rows = classify_all(
        capability_records,
        engine_version=version,
        engine_commit=commit,
    )
    entries = [measured, *capability_entries]
    block = build_block(
        entries,
        document_body=document(
            "blackbox",
            version,
            "the engine's own report; every number references this block and none "
            "restates the tree, the commit or the date beside itself",
        ),
    )

    problems = validate_block(block)
    problems.extend(validate_measurements(block, rows, expected=numeric_keys(report)))
    problems.extend(validate_measurements(block, capability_rows))
    if problems:
        raise ValueError("the report's provenance does not hold: " + "; ".join(problems[:5]))

    report["provenance"] = block
    report["measurements"] = rows
    report["capability_measurements"] = capability_rows
    return block
