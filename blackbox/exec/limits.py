"""The caps a run gets, and the difference between asked for and applied.

A cap that was requested is not a cap that was applied. The record carries both,
and a run whose applied caps differ from the requested ones is a policy
mismatch, not a success with a footnote.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Mapping

NOT_APPLIED = "not_applied"


@dataclass(frozen=True)
class Limits:
    cpus: float = 2.0
    memory_mb: int = 4096
    pids: int = 512
    wall_seconds: int = 1800
    disk_mb: int = 10240
    nofile: int = 1024
    tmpfs_mb: int = 64

    def docker_flags(self) -> list[str]:
        """The flags that ask the runtime for these caps, in one place."""
        return [
            "--cpus",
            f"{self.cpus}",
            "--memory",
            f"{self.memory_mb}m",
            # Swap equal to memory: a run cannot exceed the memory cap by
            # paging, which is how a memory cap is usually escaped.
            "--memory-swap",
            f"{self.memory_mb}m",
            "--pids-limit",
            f"{self.pids}",
            "--ulimit",
            f"nofile={self.nofile}:{self.nofile}",
            "--tmpfs",
            f"/tmp:rw,noexec,nosuid,size={self.tmpfs_mb}m",
        ]

    def requested(self) -> dict[str, Any]:
        return {
            "cpus": self.cpus,
            "memory_mb": self.memory_mb,
            "pids": self.pids,
            "wall_seconds": self.wall_seconds,
            # The writable disk is the size-limited tmpfs: the root filesystem is
            # read-only, so /tmp is the only place a run can write, and its cap
            # is the disk cap. `disk_mb` used to be a number nothing applied.
            "disk_mb": self.tmpfs_mb,
            "nofile": self.nofile,
        }


DEFAULT_LIMITS = Limits()


def _nanocpus_to_cpus(value: Any) -> float | None:
    try:
        return round(int(value) / 1_000_000_000, 3)
    except (TypeError, ValueError):
        return None


def applied_from_inspect(inspect: Mapping[str, Any]) -> dict[str, Any]:
    """Read the caps the runtime actually applied, from `docker inspect`.

    Everything here comes from the container the runtime created, not from the
    arguments we passed it. A field the runtime does not report is
    `not_applied`, never the requested value standing in for it.
    """
    host = (inspect.get("HostConfig") or {}) if inspect else {}
    memory = host.get("Memory")
    return {
        "cpus": _nanocpus_to_cpus(host.get("NanoCpus")) or NOT_APPLIED,
        "memory_mb": int(memory) // (1024 * 1024) if isinstance(memory, int) and memory else NOT_APPLIED,
        "pids": host.get("PidsLimit") if isinstance(host.get("PidsLimit"), int) else NOT_APPLIED,
        # The wall cap is enforced by the runner around the container, not by the
        # runtime, so `docker inspect` has nothing to show for it. Saying so is
        # the point: a field that reads `not_applied` on the one case whose
        # purpose is that limit invites the reader to think it was checked.
        "wall_seconds": NOT_APPLIED,
        "wall_enforced_by": "runner",
        "wall_verified": False,
        # The disk cap is the tmpfs on /tmp, the only writable path beside a
        # read-only root filesystem. Read back from the container's own Tmpfs
        # map, not from the flags that were passed.
        "disk_mb": _tmpfs_mb(host),
        "nofile": _nofile(host),
        "network_mode": host.get("NetworkMode") or NOT_APPLIED,
        "read_only_rootfs": bool(host.get("ReadonlyRootfs")),
        "cap_drop": list(host.get("CapDrop") or []),
        "user": (inspect.get("Config") or {}).get("User") or NOT_APPLIED,
    }


def _tmpfs_mb(host: Mapping[str, Any]) -> Any:
    """The size of the /tmp tmpfs as the runtime reports it, in MB."""

    tmpfs = host.get("Tmpfs") or {}
    if not isinstance(tmpfs, Mapping):
        return NOT_APPLIED
    for path, options in tmpfs.items():
        if str(path).rstrip("/") != "/tmp":
            continue
        for part in str(options).split(","):
            part = part.strip()
            if part.startswith("size="):
                value = part[len("size=") :].strip().lower()
                try:
                    if value.endswith("m"):
                        return int(value[:-1])
                    if value.endswith("g"):
                        return int(float(value[:-1]) * 1024)
                    if value.endswith("k"):
                        return max(1, int(int(value[:-1]) / 1024))
                    return int(value) // (1024 * 1024)
                except ValueError:
                    return NOT_APPLIED
    return NOT_APPLIED


def _nofile(host: Mapping[str, Any]) -> Any:
    for entry in host.get("Ulimits") or []:
        if isinstance(entry, Mapping) and entry.get("Name") == "nofile":
            return entry.get("Soft")
    return NOT_APPLIED


def mismatch(requested: Mapping[str, Any], applied: Mapping[str, Any]) -> list[str]:
    """Every cap where what was applied is not what was asked for."""
    out: list[str] = []
    for key in ("cpus", "memory_mb", "pids", "nofile", "disk_mb"):
        want = requested.get(key)
        got = applied.get(key)
        if got == NOT_APPLIED:
            out.append(f"{key}: requested {want}, applied not reported")
            continue
        if want is None:
            continue
        if key == "cpus":
            if abs(float(got) - float(want)) > 0.001:
                out.append(f"cpus: requested {want}, applied {got}")
        elif int(got) != int(want):
            out.append(f"{key}: requested {want}, applied {got}")
    if applied.get("network_mode") != "none":
        out.append(f"network: requested none, applied {applied.get('network_mode')}")
    if not applied.get("read_only_rootfs"):
        out.append("rootfs: requested read-only, applied writable")
    if "ALL" not in (applied.get("cap_drop") or []):
        out.append("capabilities: requested drop ALL, applied " + str(applied.get("cap_drop")))
    return out


def with_wall(limits: Limits, seconds: int) -> Limits:
    return replace(limits, wall_seconds=int(seconds))
