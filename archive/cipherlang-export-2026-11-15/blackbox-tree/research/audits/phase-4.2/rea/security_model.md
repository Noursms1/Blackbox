# Security Model (Phase 4.2)

**Defaults (non-negotiable, inherited + new):**
1. **Read-only** — every analyzer opens files `rb`; original bytes never written (Blackbox enforces `read_text` + confinement; REA analyzers open read-only).
2. **No execution** — binaries never executed (REA `analyze_binary` parses headers/strings; `execution_store.py` is an executor separate from analysis — excluded from MVP).
3. **No upload** — all local; no network calls in analysis path.
4. **Malformed files** — REA returns `errors=[…]` (tested); never raises out of `analyze_binary`; oversize/unknown → recorded evidence, not crash.
5. **Traversal** — `cli.collect()` confinement (`resolve().relative_to(root)`) + symlink skip reused by the adapter contract.
6. **Resource ceilings** — 2 MB/file cap, 5k-project cap, `--timeout SEC` subprocess isolation (same as Phase-4 timeout policy); REA per-file cap recommendation 4 MB for blobs (header+strings only).
7. **Isolation honesty** — subprocess **exists** for timeout, but there is **no sandbox/namespace/chroot**. "Read-only static analysis" is the true guarantee; "sandboxed" must never be claimed (matches prior audit rule).
