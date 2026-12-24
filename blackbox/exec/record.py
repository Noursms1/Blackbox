"""Execution record v2: what a run did, in the fields a verdict can rest on.

Two rules hold this file together.

1. Every field is present. A field the runtime could not report says so
   (`not_applied`, `not_measured`, `not_available`) rather than being absent or
   being filled with the requested value. A record with a hole is refused, not
   written with the hole.
2. A record that says a run is still going must be closable by the next process
   that starts. That is the demo's startup reconciliation applied to execution:
   a container that died with its host does not get to read as running.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Mapping

SCHEMA = "blackbox.execution_record.v3"

# A record that predates the version field is not an incomplete record: it is a
# v1 record, and the reader says so rather than failing it or inferring it.
# Same rule as `legacy_unclassified`: state what it is instead of saying
# nothing.
SCHEMA_V1 = "blackbox.execution_record.v1"

# The name a record uses for "the limits were read back from the runtime" is
# part of the schema, not a free label. v2 called it `applied_verified`, which
# reads as a contradiction beside `wall_verified: false`: one field says the
# caps were verified and the other says the wall cap was not. v3 calls it
# `inspect_limits_verified`, which names the source and the subject and leaves
# the wall outside without needing an explanation.
#
# Old records are not rewritten. A v2 record keeps `applied_verified` and is
# read under v2, with the mapping below and `schema_read_as` naming the version
# it was read as. The alias does not live forever: it is bound to the version
# that defined it, and a record that claims v3 with the old name is refused.
FIELD_BY_SCHEMA = {
    "blackbox.execution_record.v2": (
        "applied_verified",
        "applied_verified_from",
    ),
}

# A value that is absent is named, never filled. `unknown` is what a reader says
# when an old record does not carry a field: it does not generate a value from
# the schema version the record claims, because a value manufactured from a
# version is evidence nobody recorded.
UNKNOWN = "unknown"

NOT_MEASURED = "not_measured"
NOT_APPLIED = "not_applied"
NOT_AVAILABLE = "not_available"

NON_FINAL = ("queued", "running")
STATUSES = (
    "queued",
    "running",
    "ok",
    "failed",
    "killed_wall",
    "killed_oom",
    "policy_mismatch",
    "unverified",
    "interrupted",
    "not_started",
)

REQUIRED = (
    "schema",
    "attempt_id",
    "run_id",
    "purpose",
    "base_sha",
    "tree_sha_before",
    "tree_sha_after",
    "image_ref",
    "image_digest",
    "argv",
    "cwd",
    "container_user",
    "mounts",
    "network_mode",
    "limits_requested",
    "limits_applied",
    "limits_mismatch",
    "inspect_limits_verified",
    "inspect_limits_verified_from",
    "env_allowlist",
    "started_at",
    "finished_at",
    "duration_seconds",
    "exit_code",
    "exit_code_source",
    "signal",
    "oom_killed",
    "peak_rss_mb",
    "peak_rss_source",
    "cpu_seconds",
    "cpu_seconds_source",
    "stdout_sha256",
    "stderr_sha256",
    "stdout_bytes",
    "stderr_bytes",
    "output_limit_bytes",
    "output_truncated",
    "stdout_tail",
    "stderr_tail",
    "artifacts",
    "status",
    "interrupted",
    "reason",
)

LIMIT_KEYS = ("cpus", "memory_mb", "pids", "wall_seconds", "disk_mb", "nofile")


class RecordIncomplete(RuntimeError):
    def __init__(self, missing: list[str], path: Path | None = None):
        where = f" in {path}" if path else ""
        super().__init__("record is missing fields" + where + ": " + ", ".join(missing))
        self.missing = missing


class RecordRejected(RuntimeError):
    pass


def build(**fields: Any) -> dict[str, Any]:
    """A record with every field present, defaulting to an explicit absence."""
    record: dict[str, Any] = {
        "schema": SCHEMA,
        "attempt_id": "",
        "run_id": "",
        "purpose": "",
        "base_sha": NOT_AVAILABLE,
        "tree_sha_before": NOT_AVAILABLE,
        "tree_sha_after": NOT_AVAILABLE,
        "image_ref": "",
        "image_digest": NOT_AVAILABLE,
        "argv": [],
        "cwd": "/work",
        "container_user": NOT_APPLIED,
        "mounts": [],
        "network_mode": NOT_APPLIED,
        "limits_requested": {},
        "limits_applied": {},
        "limits_mismatch": [],
        "inspect_limits_verified": False,
        "inspect_limits_verified_from": NOT_APPLIED,
        "env_allowlist": [],
        "started_at": NOT_AVAILABLE,
        "finished_at": NOT_AVAILABLE,
        "duration_seconds": NOT_MEASURED,
        "exit_code": None,
        "exit_code_source": NOT_AVAILABLE,
        "signal": NOT_AVAILABLE,
        "oom_killed": NOT_MEASURED,
        "peak_rss_mb": NOT_MEASURED,
        "peak_rss_source": "the runtime does not report peak RSS; sampling is not enabled in v1",
        "cpu_seconds": NOT_MEASURED,
        "cpu_seconds_source": "the runtime does not report CPU time for a removed container",
        "stdout_sha256": NOT_AVAILABLE,
        "stderr_sha256": NOT_AVAILABLE,
        "stdout_bytes": 0,
        "stderr_bytes": 0,
        "output_limit_bytes": 0,
        "output_truncated": False,
        "stdout_tail": "",
        "stderr_tail": "",
        "artifacts": [],
        "status": "queued",
        "interrupted": False,
        "reason": "",
    }
    unknown = set(fields) - set(record)
    if unknown:
        raise RecordRejected("unknown record fields: " + ", ".join(sorted(unknown)))
    record.update(fields)
    return record


def _resolve_schema(record: dict[str, Any]) -> str:
    """The version this record is read under, resolved before anything else.

    It runs first on purpose: the completeness check asks for a `schema` field,
    and a record written before that field existed must not be reported as
    incomplete when what it is, is old.
    """

    declared = record.get("schema")
    if declared is None:
        record["schema"] = SCHEMA_V1
        record["schema_read_as"] = (
            "blackbox.execution_record.v1 (the record carried no schema version)"
        )
        return SCHEMA_V1
    if declared not in {SCHEMA, SCHEMA_V1, *FIELD_BY_SCHEMA}:
        raise RecordRejected(f"schema is {declared!r}, which this reader does not know")
    if declared == SCHEMA and "applied_verified" in record:
        # A v3 record that carries the v2 name is one this reader cannot trust:
        # it claims a schema it does not follow.
        raise RecordRejected(
            "a v3 record may not carry applied_verified: write inspect_limits_verified"
        )
    if declared in FIELD_BY_SCHEMA and "inspect_limits_verified" in record:
        # The same rule the other way round: the new name belongs to the version
        # that defined it, and a v2 record carrying it is refused.
        raise RecordRejected(
            "a v2 record may not carry inspect_limits_verified: its name is applied_verified"
        )
    return str(declared)


def _read_older_names(record: dict[str, Any], declared: str) -> None:
    """Read a v2 record's field name under the version that defined it.

    The record is not rewritten: the original field stays exactly as produced,
    and the reader adds the current name beside it with the version it was read
    as. A record claiming v3 with the old name is refused, because a v3 record
    that carries `applied_verified` is a record this reader cannot trust.
    """

    if declared == SCHEMA_V1:
        # The field did not exist in v1. Its absence is named, not filled: the
        # reader says `unknown` because nobody recorded whether the limits were
        # read back, and it does not derive a value from the version.
        record.setdefault("inspect_limits_verified", UNKNOWN)
        record.setdefault("inspect_limits_verified_from", UNKNOWN)
        return
    if declared not in FIELD_BY_SCHEMA:
        return
    old_verified, old_from = FIELD_BY_SCHEMA[declared]
    if old_verified not in record:
        # The field is absent from an old record. That is named, not filled: a
        # value generated from the version a record claims would be evidence
        # nobody recorded.
        record["inspect_limits_verified"] = UNKNOWN
        record["inspect_limits_verified_from"] = UNKNOWN
    else:
        value = record[old_verified]
        if not isinstance(value, bool):
            # `None` in a written record is an explicit value, and it is invalid
            # for a required boolean. Absence is not what it means.
            raise RecordRejected(
                f"{old_verified} must be a boolean, not {value!r}: an explicit "
                "None is not absence"
            )
        record["inspect_limits_verified"] = value
        record["inspect_limits_verified_from"] = record.get(old_from) or UNKNOWN
    record["schema_read_as"] = f"{declared} (read as {declared.rsplit('.', 1)[-1]})"


def validate(record: Mapping[str, Any]) -> None:
    declared = _resolve_schema(record)
    _read_older_names(record, declared)
    missing = [key for key in REQUIRED if key not in record]
    if missing:
        raise RecordIncomplete(missing)
    if record["status"] not in STATUSES:
        raise RecordRejected(f"status {record['status']!r} is not one of {STATUSES}")
    verified = record["inspect_limits_verified"]
    if verified != UNKNOWN and not isinstance(verified, bool):
        raise RecordRejected(
            f"inspect_limits_verified must be true or false, not {verified!r}: a "
            "required boolean has no absent value"
        )
    if verified == UNKNOWN and record.get("schema") != SCHEMA_V1:
        raise RecordRejected(
            "inspect_limits_verified may only be unknown in a v1 record, which "
            "predates the field"
        )

    for name in record["env_allowlist"]:
        # Names only. A value in this list would put a secret in the record.
        if not isinstance(name, str) or "=" in name or any(ch.isspace() for ch in name):
            raise RecordRejected(f"env_allowlist holds something that is not a bare name: {name!r}")

    if record["status"] in NON_FINAL:
        # A record written before the container starts has no applied caps yet.
        # What it may not do is claim a final state, which the checks below hold.
        return

    applied = record["limits_applied"]
    if not isinstance(applied, Mapping) or set(LIMIT_KEYS) - set(applied):
        raise RecordRejected("limits_applied must carry every requested cap, with not_applied where absent")

    if record["finished_at"] in (NOT_AVAILABLE, "", None):
        raise RecordRejected("a final record must carry finished_at")
    if record["status"] == "ok":
        if record["exit_code"] != 0:
            raise RecordRejected("status ok with a non-zero exit code")
        if record["limits_mismatch"]:
            raise RecordRejected("status ok with applied caps that differ from the requested ones")
        if not record["inspect_limits_verified"]:
            raise RecordRejected("status ok without the applied caps read back from the runtime")


def write(record: dict[str, Any], path: Path, *, final: bool = True) -> Path:
    validate(record)
    if final and record["status"] in NON_FINAL:
        raise RecordRejected(f"refusing to write a final record with status {record['status']!r}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)
    return path


def load(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def reconcile(directory: Path, *, reason: str = "the host restarted while this run was in flight") -> int:
    """Close every record a dead host left open, and say why.

    Idempotent: a closed record is not in a non-final state, so a second pass
    finds nothing to do.
    """
    closed = 0
    for path in sorted(Path(directory).glob("*.json")):
        try:
            record = load(path)
        except Exception:
            continue
        if record.get("status") not in NON_FINAL:
            continue
        was = record["status"]
        record.update(
            status="interrupted",
            interrupted=True,
            exit_code=None,
            finished_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            reason=f"was {was} when the host stopped; {reason}",
        )
        record["limits_applied"] = record.get("limits_applied") or {}
        for key in LIMIT_KEYS:
            record["limits_applied"].setdefault(key, NOT_APPLIED)
        write(record, path)
        closed += 1
    return closed
