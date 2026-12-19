# TOOL AUDIT — scripts/termux_validate.py (Phase 4.4.1)

**Date:** 2026-11-06 · **Method:** static read + desktop dry run + forced-failure runs. No engine changed. **Verdict: TOOL REJECTED** (see final gate below).

## Static inspection

| Area | Finding |
|------|---------|
| Functions | `is_termux()` → `main()` (single path branches off-Termux early). ON-Termux: `bench()`, `proj()`, `edge()` + security smoke. |
| Subprocess | **None in the tool.** It calls `scan()` in-process; the Phase-4 hung-parser case is *mentioned* in the docstring but never executed. Gap vs tool purpose (timeout/hung coverage claimed). |
| Test-file creation | Temp dirs via `mkdtemp` (project dirs, scan outputs). **No `shutil.rmtree`** → temp accumulates over repeated runs (minor non-engine leak). |
| Perf measurement | `perf_counter()` around `collect_facts`/`scan`. CPU not captured; `tracemalloc` absent (peak memory missing vs spec's "memory consumption" goal). `2048KB` bench will hit the 2MB cap → records `UNPARSED` (correct but mis-sized: the intended matrix was 10KB/100KB/1MB/2MB, cap makes 2MB vacuous — should be capped at 1MB or explicit "cap" label). |
| Error handling | Off-Termux path returns 0 silently (honest but indistinguishable from success in CI). On-Termux, exceptions propagate (crash with traceback — acceptable surfacing, no masking). |
| Android/Termux detection | **`PREFIX` env only** → spoofable (see Test-Integrity §). No `/data/data/com.termux` path check, no `os.uname` corroboration, no `termux-info` cross-check. |
| JSON writing | UTF-8 + `indent=2`. Written to **`phase-4.4/raw/`** (previous phase dir) — spec for this phase expects `phase-4.4.1/raw/tool_audit.json`-style audit artifacts (minor path mismatch, noted not blocked). |
| Exit codes | 0 off-Termux; 0 also on Termux success; exceptions → non-zero traceback (surface-only). No distinguishing "NOT PERFORMED" exit code (e.g. 2) — CI cannot branch on it. |

## Forced-failure proof
`PREFIX=/data/data/com.termux/files/usr python3 scripts/termux_validate.py` → `is_termux()==True` → **full matrix ran** in a non-Termux env (exit 0). That is a *fake PASS* path: a spoofed caller (or CI with that env) would produce "device" numbers with no device. Correct behaviour must be rejection (non-zero + explanation) when Termux is not *actually* present.
