# Security Notes (RC1)

**What it does:** static parsing only. It never executes analyzed files, never uploads to the network, never writes outside the output directory.

**Controls (measured, not claimed):** read-only handling; symlink traversal blocked; size cap 2MB/file; project cap 5k files; subprocess `--timeout SEC` isolation for hung parses; findings retained (never silently dropped).

**What it does NOT do:** No sandbox, no chroot, no userspace isolation, no `RLIMIT`. These are explicitly out of scope and must never be described as present.
