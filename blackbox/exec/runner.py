"""Run one command in one container, and record what the runtime actually did.

The runner never trusts its own arguments. It asks the runtime what it applied,
and a run whose applied caps differ from the requested ones is a policy
mismatch: the record says so and the run does not count as a success.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from blackbox.exec.limits import (
    DEFAULT_LIMITS,
    NOT_APPLIED,
    Limits,
    applied_from_inspect,
    mismatch,
)
from blackbox.exec.record import NOT_AVAILABLE, build, reconcile, write

CONTAINER_USER = "10001:10001"
OUTPUT_LIMIT_BYTES = 1_048_576


class RunError(RuntimeError):
    pass


@dataclass
class RunResult:
    record: dict[str, Any]
    record_path: Path
    stdout_path: Path
    stderr_path: Path

    @property
    def status(self) -> str:
        return str(self.record["status"])


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _digest(path: Path) -> tuple[str, int, str, bool]:
    """sha256 and byte count of a stream, plus the head kept in the record."""
    hasher = hashlib.sha256()
    size = 0
    head = b""
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            hasher.update(chunk)
            size += len(chunk)
            if len(head) < OUTPUT_LIMIT_BYTES:
                head += chunk[: OUTPUT_LIMIT_BYTES - len(head)]
    truncated = size > len(head)
    return hasher.hexdigest(), size, head.decode("utf-8", "replace"), truncated


def container_argv(
    *,
    runtime: str,
    name: str,
    image: str,
    argv: Sequence[str],
    limits: Limits,
    mounts: Iterable[tuple[str, str, str]],
    env_allowlist: Iterable[str],
    container_user: str = CONTAINER_USER,
    cwd: str = "/work",
) -> list[str]:
    """The full runtime command. Containment is not optional and not a flag."""
    flags = [
        runtime,
        "run",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--user",
        container_user,
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        *limits.docker_flags(),
    ]
    for host, container, mode in mounts:
        flags += ["-v", f"{host}:{container}:{mode}"]
    for variable in env_allowlist:
        # Bare name only: the runtime copies the value from its own environment,
        # so no value is ever written into the argv or the record.
        flags += ["-e", variable]
    flags += ["-w", cwd, image, *argv]
    return flags


def run(
    *,
    purpose: str,
    argv: Sequence[str],
    image: str,
    workdir: Path,
    records_dir: Path,
    attempt_id: str = "",
    base_sha: str = NOT_AVAILABLE,
    tree_sha_before: str = NOT_AVAILABLE,
    tree_sha_after: str = NOT_AVAILABLE,
    limits: Limits = DEFAULT_LIMITS,
    env_allowlist: Sequence[str] = (),
    mounts: Iterable[tuple[str, str, str]] = (),
    container_user: str = CONTAINER_USER,
    runtime: str = "docker",
    image_digest: str = NOT_AVAILABLE,
    run_id: str | None = None,
    reconcile_first: bool = True,
) -> RunResult:
    records_dir = Path(records_dir)
    records_dir.mkdir(parents=True, exist_ok=True)
    if reconcile_first:
        reconcile(records_dir)

    run_id = run_id or uuid.uuid4().hex[:16]
    name = f"bbx-{run_id}"
    record_path = records_dir / f"{run_id}.json"
    stdout_path = records_dir / f"{run_id}.stdout"
    stderr_path = records_dir / f"{run_id}.stderr"

    command = container_argv(
        runtime=runtime,
        name=name,
        image=image,
        argv=argv,
        limits=limits,
        mounts=mounts,
        env_allowlist=env_allowlist,
        container_user=container_user,
    )

    record = build(
        attempt_id=attempt_id,
        run_id=run_id,
        purpose=purpose,
        base_sha=base_sha,
        tree_sha_before=tree_sha_before,
        tree_sha_after=tree_sha_after,
        image_ref=image,
        image_digest=image_digest,
        argv=list(argv),
        cwd="/work",
        container_user=container_user,
        mounts=[{"source": h, "target": c, "mode": m} for h, c, m in mounts],
        limits_requested=limits.requested(),
        env_allowlist=list(env_allowlist),
        output_limit_bytes=OUTPUT_LIMIT_BYTES,
        status="running",
        started_at=_now(),
    )
    # Written before the container starts: a crash leaves a record the next
    # process can close, instead of leaving nothing behind.
    write(record, record_path, final=False)

    started = time.monotonic()
    timed_out = False
    cli_exit: int | None = None
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            timeout=limits.wall_seconds,
            check=False,
        )
        cli_exit = completed.returncode
        stdout_path.write_bytes(completed.stdout)
        stderr_path.write_bytes(completed.stderr)
    except subprocess.TimeoutExpired as expired:
        timed_out = True
        stdout_path.write_bytes(expired.stdout or b"")
        stderr_path.write_bytes(expired.stderr or b"")
        subprocess.run(
            [runtime, "kill", "--signal", "KILL", name],
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as missing:
        duration = round(time.monotonic() - started, 3)
        record.update(
            status="not_started",
            finished_at=_now(),
            duration_seconds=duration,
            reason=f"the container runtime is not available: {missing}",
            limits_applied={key: NOT_APPLIED for key in record["limits_requested"]},
        )
        write(record, record_path)
        raise RunError(f"container runtime {runtime!r} not available") from missing

    duration = round(time.monotonic() - started, 3)

    inspect = _inspect(runtime, name)
    applied = applied_from_inspect(inspect) if inspect else {key: NOT_APPLIED for key in limits.requested()}
    applied.setdefault("network_mode", NOT_APPLIED)
    applied.setdefault("read_only_rootfs", False)
    applied.setdefault("cap_drop", [])
    applied.setdefault("user", NOT_APPLIED)

    differences = mismatch(limits.requested(), applied) if inspect else [
        "the runtime did not report the applied configuration"
    ]

    state = (inspect or {}).get("State") or {}
    exit_code = state.get("ExitCode") if inspect else None
    exit_source = "runtime_inspect" if isinstance(exit_code, int) else NOT_AVAILABLE
    if not inspect and cli_exit is not None:
        exit_code = cli_exit
        exit_source = "runtime_cli"

    oom = state.get("OOMKilled") if inspect else "not_measured"

    if timed_out:
        status = "killed_wall"
    elif not inspect:
        status = "unverified"
    elif differences:
        status = "policy_mismatch"
    elif oom is True:
        status = "killed_oom"
    elif exit_code == 0:
        status = "ok"
    else:
        status = "failed"

    out_digest, out_bytes, out_head, out_truncated = _digest(stdout_path)
    err_digest, err_bytes, err_head, err_truncated = _digest(stderr_path)

    record.update(
        status=status,
        finished_at=_now(),
        duration_seconds=duration,
        exit_code=exit_code,
        exit_code_source=exit_source,
        signal=9 if timed_out else NOT_AVAILABLE,
        oom_killed=oom,
        limits_applied=applied,
        limits_mismatch=differences,
        inspect_limits_verified=bool(inspect),
        inspect_limits_verified_from=(f"{runtime} inspect {name} at {_now()}" if inspect else NOT_APPLIED),
        network_mode=applied.get("network_mode", NOT_APPLIED),
        stdout_sha256=out_digest,
        stderr_sha256=err_digest,
        stdout_bytes=out_bytes,
        stderr_bytes=err_bytes,
        output_truncated=bool(out_truncated or err_truncated),
        stdout_tail=out_head[-4000:],
        stderr_tail=err_head[-4000:],
        reason=_reason(status, differences, timed_out, oom, exit_code),
    )
    write(record, record_path)

    subprocess.run([runtime, "rm", "-f", name], capture_output=True, check=False)

    return RunResult(record=record, record_path=record_path, stdout_path=stdout_path, stderr_path=stderr_path)


def _inspect(runtime: str, name: str) -> Mapping[str, Any] | None:
    try:
        completed = subprocess.run(
            [runtime, "inspect", name],
            capture_output=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    try:
        parsed = json.loads(completed.stdout.decode("utf-8", "replace"))
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, list) and parsed:
        return parsed[0]
    return None


def _reason(
    status: str,
    differences: Sequence[str],
    timed_out: bool,
    oom: Any,
    exit_code: Any,
) -> str:
    if status == "killed_wall":
        return "the run exceeded its wall-clock cap and was killed"
    if status == "policy_mismatch":
        return "applied configuration differs from the requested one: " + "; ".join(differences)
    if status == "unverified":
        return "the runtime did not report the applied configuration, so the run cannot be a success"
    if status == "killed_oom":
        return "the kernel killed the run at the memory cap"
    if status == "failed":
        return f"the run exited {exit_code}"
    return ""
