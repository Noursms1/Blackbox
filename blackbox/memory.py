"""The memory a run is allowed to use, stated once and enforced while it runs.

Two things went wrong at scale and both were the same mistake: a pass built the
whole tree before it answered. `blackbox.datafiles` kept every parsed module
(its `ast` tree and a second copy of its text) alive from the read to the end of
its fixpoint, and `blackbox.guardcoverage` kept every file's `ast` tree plus a
dictionary entry for every source line of every function. Neither number was
stated anywhere, so neither could be exceeded on purpose - only discovered when
the process died.

This module states them:

- **budget**: the resident memory a run may use, in MB. Read from
  `BLACKBOX_MEMORY_BUDGET_MB`, default `DEFAULT_BUDGET_MB`. A pass that crosses
  it raises `MemoryBudgetExceeded` naming the stage and the number, instead of
  being killed by the kernel with no record of which stage was running.
- **in-flight ceiling**: how many files' parsed products may be alive at once.
  Read from `BLACKBOX_FILES_IN_FLIGHT`, default `DEFAULT_FILES_IN_FLIGHT`. Every
  whole-tree pass holds one file's products, extracts the rows it needs, and
  releases them before it opens the next file, so the ceiling is a property of
  the code rather than a hope about the allocator.

The budget is checked at batch boundaries, not on every allocation: a check is a
`/proc` read, and one per file would cost more than the analysis. `BATCH_FILES`
is how many files pass between checks.

What this does not do: it does not cap a tree that genuinely needs more than the
budget. A tree whose compact model does not fit is reported as a refused run
with the stage and the size, which is a fact a caller can act on; silently
dropping rows to fit would be a worse answer than stopping.
"""

from __future__ import annotations

import os

DEFAULT_BUDGET_MB = 768
DEFAULT_FILES_IN_FLIGHT = 1
DEFAULT_BATCH_FILES = 64


class MemoryBudgetExceeded(RuntimeError):
    """A stage crossed the stated budget. The message names the stage and size."""


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(float(raw))
    except ValueError:
        return default
    return value if value > 0 else default


def budget_mb() -> int:
    """The budget this run is held to, in MB."""

    return _env_int("BLACKBOX_MEMORY_BUDGET_MB", DEFAULT_BUDGET_MB)


def files_in_flight() -> int:
    """How many files' parsed products a pass may hold at once."""

    return _env_int("BLACKBOX_FILES_IN_FLIGHT", DEFAULT_FILES_IN_FLIGHT)


def batch_files() -> int:
    """Files between two budget checks, and the batch a pass releases in."""

    return _env_int("BLACKBOX_BATCH_FILES", DEFAULT_BATCH_FILES)


def current_rss_mb() -> float:
    """Resident memory of this process, in MB.

    `/proc/self/statm` is the live figure; `ru_maxrss` is the high-water mark
    and never falls, so it cannot be used to decide whether the process is
    inside its budget now. Where `/proc` is unreadable the high-water mark is
    the answer, and it is conservative rather than optimistic.
    """

    try:
        with open("/proc/self/statm", "r", encoding="ascii") as handle:
            fields = handle.read().split()
        return round(int(fields[1]) * 4096 / (1024 * 1024), 1)
    except (OSError, IndexError, ValueError):
        import resource

        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def check(stage: str, limit_mb: int | None = None) -> float:
    """Raise if this process is over its budget, and return what it measured.

    The stage is named in the message because "out of memory" without a stage is
    the report this exists to replace.
    """

    limit = limit_mb if limit_mb is not None else budget_mb()
    used = current_rss_mb()
    if used > limit:
        raise MemoryBudgetExceeded(
            f"{stage} is holding {used} MB, over the {limit} MB budget "
            "(BLACKBOX_MEMORY_BUDGET_MB). The run stops here with the stage named "
            "rather than being killed without one."
        )
    return used


def should_check(index: int, every: int | None = None) -> bool:
    """Whether the file at `index` (1-based) is a batch boundary."""

    every = every if every is not None else batch_files()
    return index % every == 0
