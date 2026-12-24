"""P1: the execution record says what the runtime applied, not what we asked for."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

import pytest

from blackbox.exec import limits as limits_module
from blackbox.exec import record as record_module
from blackbox.exec import runner as runner_module
from blackbox.exec.limits import Limits
from blackbox.exec.record import (
    REQUIRED,
    RecordIncomplete,
    RecordRejected,
    build,
    reconcile,
    validate,
    write,
)
from blackbox.exec.runner import RunError, container_argv, run

STUB = """#!/bin/sh
case "$1" in
  run)
    printf '%s\\n' "$@" > "$STUB_ARGV"
    if [ -n "$STUB_STDOUT" ]; then printf '%s' "$STUB_STDOUT"; fi
    if [ -n "$STUB_STDERR" ]; then printf '%s' "$STUB_STDERR" >&2; fi
    if [ -n "$STUB_SLEEP" ]; then exec sleep "$STUB_SLEEP"; fi
    exit "${STUB_EXIT:-0}"
    ;;
  inspect)
    if [ "${STUB_INSPECT_FAIL:-0}" = "1" ]; then exit 1; fi
    cat "$STUB_INSPECT"
    ;;
  kill)
    echo killed > "$STUB_KILLED"
    ;;
  rm)
    exit 0
    ;;
esac
exit 0
"""


def inspect_doc(
    *,
    exit_code: int = 0,
    oom: bool = False,
    memory_mb: int = 4096,
    cpus_nano: int = 2_000_000_000,
    pids: int = 512,
    nofile: int = 1024,
    network: str = "none",
    read_only: bool = True,
    cap_drop: tuple[str, ...] = ("ALL",),
    user: str = "10001:10001",
    tmpfs: str = "/tmp:rw,noexec,nosuid,size=64m",
) -> list[dict]:
    return [
        {
            "Config": {"User": user},
            "HostConfig": {
                "Memory": memory_mb * 1024 * 1024,
                "NanoCpus": cpus_nano,
                "PidsLimit": pids,
                "ReadonlyRootfs": read_only,
                "NetworkMode": network,
                "CapDrop": list(cap_drop),
                "Ulimits": [{"Name": "nofile", "Soft": nofile, "Hard": nofile}],
                # The only writable path beside a read-only root filesystem, and
                # therefore the disk cap. A real inspect carries this map.
                "Tmpfs": {"/tmp": tmpfs},
            },
            "State": {"ExitCode": exit_code, "OOMKilled": oom},
        }
    ]


@pytest.fixture()
def fake_runtime(tmp_path, monkeypatch):
    def _make(doc=None, **env):
        path = tmp_path / "fake-docker"
        path.write_text(STUB, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
        inspect_path = tmp_path / "inspect.json"
        inspect_path.write_text(json.dumps(doc if doc is not None else inspect_doc()), encoding="utf-8")
        monkeypatch.setenv("STUB_INSPECT", str(inspect_path))
        monkeypatch.setenv("STUB_ARGV", str(tmp_path / "argv.txt"))
        monkeypatch.setenv("STUB_KILLED", str(tmp_path / "killed.txt"))
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        return str(path)

    return _make


def _run(tmp_path, runtime, **kwargs):
    defaults = dict(
        purpose="fixture",
        argv=["python3", "-c", "print('hi')"],
        image="blackbox/attempt:test",
        workdir=tmp_path / "work",
        records_dir=tmp_path / "records",
        attempt_id="a-0001",
        base_sha="0" * 40,
        tree_sha_before="1" * 40,
        runtime=runtime,
    )
    defaults.update(kwargs)
    return run(**defaults)


# --------------------------------------------------------------- containment flags


def test_container_argv_carries_every_containment_flag():
    argv = container_argv(
        runtime="docker",
        name="bbx-1",
        image="img",
        argv=["true"],
        limits=Limits(),
        mounts=[("/tmp/work", "/work", "rw")],
        env_allowlist=["HOME"],
    )
    joined = " ".join(argv)
    for expected in (
        "--network none",
        "--read-only",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--pids-limit 512",
        "--memory 4096m",
        "--memory-swap 4096m",
        "--cpus 2.0",
        "--ulimit nofile=1024:1024",
        "--user 10001:10001",
    ):
        assert expected in joined, expected
    assert "-v /tmp/work:/work:rw" in joined
    assert "-e HOME" in joined and "HOME=" not in joined


# --------------------------------------------------------------------- the record


def test_a_clean_run_is_ok_and_verified(tmp_path, fake_runtime):
    runtime = fake_runtime(inspect_doc())
    result = _run(tmp_path, runtime, env_allowlist=("HOME",))

    assert result.status == "ok"
    record = result.record
    assert record["exit_code"] == 0
    assert record["exit_code_source"] == "runtime_inspect"
    assert record["inspect_limits_verified"] is True
    assert record["limits_applied"]["memory_mb"] == 4096
    assert record["limits_mismatch"] == []
    assert record["network_mode"] == "none"
    assert set(REQUIRED) - set(record) == set()
    validate(record)


def test_applied_caps_differing_from_requested_is_a_policy_mismatch(tmp_path, fake_runtime):
    runtime = fake_runtime(inspect_doc(memory_mb=2048))
    result = _run(tmp_path, runtime)

    assert result.status == "policy_mismatch"
    assert any("memory_mb" in item for item in result.record["limits_mismatch"])


def test_network_applied_as_bridge_is_a_policy_mismatch(tmp_path, fake_runtime):
    runtime = fake_runtime(inspect_doc(network="bridge"))
    result = _run(tmp_path, runtime)

    assert result.status == "policy_mismatch"
    assert any("network" in item for item in result.record["limits_mismatch"])


def test_oom_kill_is_its_own_status(tmp_path, fake_runtime):
    runtime = fake_runtime(inspect_doc(exit_code=137, oom=True))
    result = _run(tmp_path, runtime)

    assert result.status == "killed_oom"
    assert result.record["exit_code"] == 137
    assert result.record["oom_killed"] is True


def test_wall_clock_kill_records_the_signal(tmp_path, fake_runtime):
    runtime = fake_runtime(inspect_doc(), STUB_SLEEP="5")
    result = _run(tmp_path, runtime, limits=Limits(wall_seconds=1))

    assert result.status == "killed_wall"
    assert result.record["signal"] == 9
    assert Path(os.environ["STUB_KILLED"]).is_file()


def test_no_runtime_is_not_a_success(tmp_path):
    with pytest.raises(RunError):
        _run(tmp_path, "/nonexistent/docker-binary")
    written = list((tmp_path / "records").glob("*.json"))
    assert written, "a failed start must still leave a record"
    assert json.loads(written[0].read_text())["status"] == "not_started"


def test_unreadable_runtime_configuration_is_unverified(tmp_path, fake_runtime):
    runtime = fake_runtime(inspect_doc(), STUB_INSPECT_FAIL="1")
    result = _run(tmp_path, runtime)

    assert result.status == "unverified"
    assert result.record["inspect_limits_verified"] is False
    assert "cannot be a success" in result.record["reason"]


def test_output_is_hashed_and_truncation_is_flagged(tmp_path, fake_runtime, monkeypatch):
    monkeypatch.setattr(runner_module, "OUTPUT_LIMIT_BYTES", 10)
    payload = "x" * 100
    runtime = fake_runtime(inspect_doc(), STUB_STDOUT=payload)
    result = _run(tmp_path, runtime)

    assert result.record["output_truncated"] is True
    assert result.record["stdout_bytes"] == 100
    assert result.record["stdout_sha256"] == hashlib.sha256(payload.encode()).hexdigest()


# ------------------------------------------------------------------ record rules


def test_a_value_in_the_env_allowlist_is_rejected():
    with pytest.raises(RecordRejected):
        validate(build(env_allowlist=["TOKEN=abc"]))


def test_a_record_with_a_hole_is_refused():
    record = build()
    record.pop("base_sha")
    with pytest.raises(RecordIncomplete) as error:
        validate(record)
    assert "base_sha" in str(error.value)


def test_a_final_record_cannot_still_be_running(tmp_path):
    with pytest.raises(RecordRejected):
        write(build(status="running"), tmp_path / "r.json")


def test_ok_without_verified_caps_is_refused():
    record = build(status="ok", finished_at="2026-01-01T00:00:00Z", exit_code=0, inspect_limits_verified=False)
    record["limits_applied"] = {key: 0 for key in record_module.LIMIT_KEYS}
    with pytest.raises(RecordRejected):
        validate(record)


def test_reconcile_closes_a_running_record_once(tmp_path):
    path = tmp_path / "r.json"
    write(build(status="running", started_at="2026-01-01T00:00:00Z"), path, final=False)

    assert reconcile(tmp_path) == 1
    closed = json.loads(path.read_text())
    assert closed["status"] == "interrupted"
    assert closed["interrupted"] is True
    assert closed["exit_code"] is None
    assert "was running" in closed["reason"]
    assert reconcile(tmp_path) == 0


def test_a_limit_the_runtime_does_not_report_is_not_applied():
    from blackbox.exec.limits import NOT_APPLIED, applied_from_inspect

    applied = applied_from_inspect({"HostConfig": {}, "Config": {}})
    assert applied["memory_mb"] == NOT_APPLIED
    assert applied["disk_mb"] == NOT_APPLIED
    assert limits_module.NOT_APPLIED == NOT_APPLIED


# ----------------------------------------------------------------------- the gate


def _gate_record(**over):
    record = build(
        status="ok",
        finished_at="2026-01-01T00:00:00Z",
        exit_code=0,
        inspect_limits_verified=True,
        network_mode="none",
        limits_applied={
            "cpus": 2.0,
            "memory_mb": 4096,
            "pids": 512,
            "wall_seconds": "not_applied",
            "disk_mb": "not_applied",
            "nofile": 1024,
            "network_mode": "none",
            "read_only_rootfs": True,
            "cap_drop": ["ALL"],
            "user": "10001:10001",
        },
    )
    record.update(over)
    return record


def _case(name):
    from blackbox.exec.gate import CASES

    return next(case for case in CASES if case.name == name)


def test_the_gate_passes_a_record_that_shows_the_container_was_isolated():
    from blackbox.exec.gate import check

    assert check(_case("clean"), _gate_record(), "clean fixture ran\n") == []


def test_the_gate_fails_a_record_whose_network_was_not_none():
    from blackbox.exec.gate import check

    problems = check(_case("clean"), _gate_record(network_mode="bridge"), "clean fixture ran\n")
    assert any("network mode" in problem for problem in problems)


def test_the_gate_fails_a_record_with_a_cap_mismatch():
    from blackbox.exec.gate import check

    record = _gate_record(limits_mismatch=["memory_mb: requested 4096, applied 2048"])
    assert any("applied caps differ" in problem for problem in check(_case("clean"), record, "clean fixture ran\n"))


def test_the_gate_fails_a_wall_kill_without_signal_9():
    from blackbox.exec.gate import check

    record = _gate_record(status="killed_wall", exit_code=137, signal=15)
    assert any("signal" in problem for problem in check(_case("spin"), record, ""))


def test_the_gate_does_not_trust_the_fixture_when_it_reports_a_connection():
    from blackbox.exec.gate import check

    problems = check(_case("egress"), _gate_record(), "tcp 1.1.1.1:443 CONNECTED\negress fixture finished\n")
    assert any("CONNECTED" in problem for problem in problems)


def test_the_disk_cap_is_the_tmpfs_and_is_read_back_from_the_runtime(tmp_path, fake_runtime):
    """The only writable path beside a read-only rootfs is the disk cap."""

    runtime = fake_runtime(inspect_doc())
    result = _run(tmp_path, runtime)

    assert result.record["limits_applied"]["disk_mb"] == 64
    assert result.record["limits_mismatch"] == []
    assert result.record["inspect_limits_verified"] is True


def test_a_tmpfs_smaller_than_asked_is_a_policy_mismatch(tmp_path, fake_runtime):
    """A disk cap the runtime did not apply is caught, not assumed."""

    runtime = fake_runtime(inspect_doc(tmpfs="/tmp:rw,noexec,nosuid,size=8m"))
    result = _run(tmp_path, runtime)

    assert result.status == "policy_mismatch"
    assert any("disk_mb" in item for item in result.record["limits_mismatch"])


def test_the_wall_cap_says_who_enforced_it_and_that_it_is_unverified(tmp_path, fake_runtime):
    """A limit the runtime does not enforce is named, not left reading not_applied."""

    runtime = fake_runtime(inspect_doc())
    result = _run(tmp_path, runtime)

    assert result.record["limits_applied"]["wall_seconds"] == "not_applied"
    assert result.record["limits_applied"]["wall_enforced_by"] == "runner"
    assert result.record["limits_applied"]["wall_verified"] is False


def test_an_unknown_schema_version_is_refused_rather_than_guessed():
    record = build()
    record["schema"] = "blackbox.execution_record.v9"

    with pytest.raises(RecordRejected):
        validate(record)


def _v3(**fields):
    """A complete v3 record, built the way the writer builds one."""

    record = build()
    record.update(fields)  # set directly: build() refuses a field its schema does not know
    record["limits_applied"] = {
        key: "not_applied"
        for key in ("cpus", "memory_mb", "pids", "wall_seconds", "disk_mb", "nofile")
    }
    return record


def _v2(**fields):
    """A v2 record: the old field name, no new one, and its own version."""

    record = _v3(**fields)
    record["schema"] = "blackbox.execution_record.v2"
    record.pop("inspect_limits_verified", None)
    record.pop("inspect_limits_verified_from", None)
    record.setdefault("applied_verified", False)
    record.setdefault("applied_verified_from", "docker inspect bbx-1 at 2026-12-24T23:00:14Z")
    return record


def _v1():
    """A record written before the version field existed."""

    record = _v3()
    record.pop("schema", None)
    record.pop("inspect_limits_verified", None)
    record.pop("inspect_limits_verified_from", None)
    return record


def test_1_a_v2_record_keeps_its_own_field_name_and_is_read_under_v2():
    v2 = _v2(applied_verified=True)

    validate(v2)

    assert v2["applied_verified"] is True          # the original is untouched
    assert v2["inspect_limits_verified"] is True   # read under the version that defined it
    assert "v2" in v2["schema_read_as"]


def test_2_a_v2_record_with_an_explicit_none_is_refused():
    """None is a value, not absence, and it is invalid for a required boolean."""

    v2 = _v2(applied_verified=None)

    with pytest.raises(RecordRejected):
        validate(v2)


def test_3_a_v3_record_may_not_carry_the_v2_field_name():
    v3 = _v3(applied_verified=True)

    with pytest.raises(RecordRejected):
        validate(v3)


def test_4_a_v3_record_with_an_explicit_none_is_refused():
    v3 = _v3(inspect_limits_verified=None)

    with pytest.raises(RecordRejected):
        validate(v3)


def test_5_a_v2_record_may_not_carry_the_v3_field_name():
    """By symmetry with 3: a name belongs to the version that defined it."""

    v2 = _v2()
    v2["inspect_limits_verified"] = True

    with pytest.raises(RecordRejected):
        validate(v2)


def test_a_record_with_no_schema_version_is_read_as_v1_and_says_so():
    old = _v1()

    validate(old)

    assert old["schema"] == "blackbox.execution_record.v1"
    assert "carried no schema version" in old["schema_read_as"]
