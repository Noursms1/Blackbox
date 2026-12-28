"""The numbers this engine carries about itself, and how each one is classified.

The capability baseline is a document, and a document cannot stop a number from
being printed without its limits. This module is the same numbers as data, so
the report can carry them with the provenance contract applied and refuse to
print a value that does not rest on a record.

A record is transcribed from the source it names, with the facts that source
states and nothing else. Classification then answers one question per record:

- every fact recorded (tree, commit, date, engine, config) and the engine that
  measured it is the engine printing it -> ``carried_verified``;
- every fact recorded, but the engine or the corpus has moved since -> ``stale``,
  with the change named. A superseded record of the same corpus is stale too:
  the corpus moved and a newer record says so;
- a fact missing, or a re-measurement that did not complete -> ``unverified``,
  with the reason, no current value, and the old figures isolated in
  ``last_measurement``.

The first record to be transcribed this way was the weakest one, Ruby on
discourse, because a rule that only survives its strongest case is not a rule.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from blackbox import analyser_digest, provenance

SCHEMA = "blackbox.capability_measurements.v1"
RECORD_PATH = Path(__file__).with_name("capability_measurements.json")


def load(path: Path | None = None) -> list[dict[str, Any]]:
    document = json.loads((path or RECORD_PATH).read_text(encoding="utf-8"))
    if document.get("schema") != SCHEMA:
        raise ValueError(
            f"{path or RECORD_PATH} declares {document.get('schema')!r}, not {SCHEMA!r}"
        )
    return list(document.get("records") or [])


def _engine_label(record: Mapping[str, Any]) -> str:
    engine = record.get("engine") or {}
    return f"{engine.get('version') or 'unknown'}@{engine.get('commit') or 'unknown'}"


def _isolated(record: Mapping[str, Any]) -> dict[str, Any]:
    """The record as a past measurement: its own tree, date and engine, isolated.

    Nothing here is a current value. It is kept because a record that quietly
    replaces its own figures cannot be audited, and because the reader is
    entitled to see what the old number was and what it was measured on.
    """

    return {
        "tree": record.get("tree"),
        "commit": record.get("commit"),
        "measured_at": record.get("measured_at"),
        "engine": _engine_label(record) if record.get("engine") else None,
        "values": [dict(item) for item in record.get("values") or []],
    }


def _newest_by_corpus(records: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    newest: dict[str, Mapping[str, Any]] = {}
    for record in records:
        corpus = str(record.get("corpus") or record.get("id") or "")
        current = newest.get(corpus)
        if current is None or str(record.get("measured_at") or "") > str(current.get("measured_at") or ""):
            newest[corpus] = record
    return newest


def classify(
    record: Mapping[str, Any],
    *,
    engine_version: str,
    engine_commit: str,
    newest: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """One record, as a provenance entry."""

    subject = str(record.get("subject") or record.get("id") or "a capability measurement")
    note = str(record.get("record") or "")

    if record.get("reasons"):
        last = record.get("last_measurement") or _isolated(record)
        return provenance.unverified(
            subject=subject,
            reasons=list(record["reasons"]),
            source={
                "tree": record.get("tree"),
                "config": record.get("config"),
            },
            last_measurement=last,
            note=(
                f"{note}. {str(record.get('attempt_note') or '').capitalize()}. No current "
                "figure exists and none is substituted for the old one."
                if record.get("attempted_at")
                else note
            ),
        )

    # The measurement's identity is the analyser, not the commit: the digest is
    # derived from the engine commit the record names, so a record measured
    # before the digest existed is judged by its own tree rather than stamped.
    pairs = analyser_digest.families_for(record.get("families") or [])
    recorded_engine = record.get("engine") or {}
    recorded_commit = str(recorded_engine.get("commit") or "")
    recorded_digests = (
        analyser_digest.at_commit_set(pairs, recorded_commit) if pairs and recorded_commit else None
    )
    running_digests = analyser_digest.current_set(pairs) if pairs else {}

    entry = provenance.carried(
        subject=subject,
        tree=str(record.get("tree") or ""),
        commit=record.get("commit"),
        measured_at=record.get("measured_at"),
        engine_version=recorded_engine.get("version"),
        engine_commit=recorded_engine.get("commit"),
        config=record.get("config"),
        digests=analyser_digest.summarise(recorded_digests) if recorded_digests else None,
        note=note,
    )
    if entry["state"] == "unverified":
        # A carried number missing a fact is unverified, and the figures it was
        # carrying stay with it as an isolated past measurement rather than in a
        # row that would print them as current.
        return provenance.unverified(
            subject=subject,
            reasons=entry["reasons"],
            source=entry["source"],
            last_measurement=_isolated(record),
            note=note,
        )

    invalidators: list[dict[str, str]] = []
    engine_moved: dict[str, Any] | None = None
    running_label = f"{engine_version}@{engine_commit or 'unknown'}"
    if recorded_engine.get("commit") != engine_commit or recorded_engine.get("version") != engine_version:
        if recorded_digests is None:
            # The commit moved and the analyser cannot be shown to be the same,
            # so the number is stale: an undemonstrated claim of inertness is
            # the formal conservatism this rule exists to replace, not a licence
            # to skip the check.
            invalidators.append(
                {
                    "what": "engine",
                    "was": _engine_label(record),
                    "now": running_label,
                }
            )
        else:
            moved = analyser_digest.compare(recorded_digests, running_digests)
            if moved:
                invalidators.append(
                    {
                        "what": "engine",
                        "was": f"{_engine_label(record)} "
                        + ",".join(f"{key}={recorded_digests[key]['digest']}" for key in moved),
                        "now": f"{running_label} "
                        + ",".join(f"{key}={running_digests[key]['digest']}" for key in moved),
                    }
                )
            else:
                # The engine commit moved and the analyser did not: the number
                # is still the measurement it was, and the movement is recorded
                # as information about the record rather than as an invalidator.
                engine_moved = {
                    "was": _engine_label(record),
                    "now": running_label,
                    "digests_unchanged": sorted(recorded_digests),
                }
    if newest is not None and newest.get("id") != record.get("id"):
        if str(newest.get("commit") or "") != str(record.get("commit") or ""):
            invalidators.append(
                {
                    "what": "tree",
                    "was": str(record.get("commit") or "not recorded"),
                    "now": str(newest.get("commit") or "not recorded"),
                }
            )
    if invalidators:
        return provenance.stale(
            entry,
            invalidated_by=invalidators,
            engine_moved=engine_moved,
            note=(
                f"{note}. Measured on {record.get('tree')} at "
                f"{record.get('commit')} by {_engine_label(record)}; "
                "what it rested on has moved since."
            ),
        )
    if engine_moved:
        entry = {**entry}
        body = {key: value for key, value in {**entry, "engine_moved": engine_moved}.items() if key != "provenance_id"}
        entry["engine_moved"] = engine_moved
        entry["provenance_id"] = provenance.ID_PREFIX + provenance._digest(body)
    return entry


def classify_all(
    records: Iterable[Mapping[str, Any]] | None = None,
    *,
    engine_version: str,
    engine_commit: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Every recorded measurement, classified, with the rows it may print.

    Only the newest record of a corpus produces rows: the older ones are kept as
    entries that name what replaced them, because two rows for one number would
    be two answers to one question. A record whose entry is unverified produces a
    row with no numerator, so the place where the number would be printed says
    why it is not.
    """

    items = list(records if records is not None else load())
    newest = _newest_by_corpus(items)
    entries: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    for record in items:
        corpus = str(record.get("corpus") or record.get("id") or "")
        entry = classify(
            record,
            engine_version=engine_version,
            engine_commit=engine_commit,
            newest=newest.get(corpus),
        )
        entries.append(entry)
        if newest.get(corpus) is not record:
            continue
        if entry["state"] == "unverified":
            for value in record.get("values") or []:
                rows.append(
                    provenance.row(
                        str(value.get("key") or ""),
                        entry["provenance_id"],
                        numerator=None,
                        denominator=None,
                        unit=str(value.get("unit") or ""),
                    )
                )
            if not record.get("values"):
                rows.append(
                    provenance.row(
                        f"capability.{corpus}.resolved_share",
                        entry["provenance_id"],
                        numerator=None,
                        denominator=None,
                        unit="percent",
                    )
                )
            continue
        for value in record.get("values") or []:
            rows.append(
                provenance.row(
                    str(value.get("key") or ""),
                    entry["provenance_id"],
                    numerator=value.get("numerator"),
                    denominator=value.get("denominator"),
                    unit=str(value.get("unit") or ""),
                )
            )
    return entries, rows
