# INSPECT Report — Phase 4.3

**Date:** 2026-11-06 · Read-only baseline (no engine edit before audit findings).

## What exists
- Git: 3 commits; working tree carries all Phase-3/4/4.1/4.2 engine+research uncommitted. Tracked diff limited to `cli/languages/report_md.py` (P1). No hidden edits.
- Phase-4/4.1/4.2 deliverables + all raws preserved with original timestamps (no overwrite).
- Tests today: **46/46 OK** (6+15+13+12).
- **Termux identity: NOT Termux** (Android kernel `aarch64`, Python 3.12.3, ABI OK, but no `/system/build.prop`, no `getprop`, no `TERMUX/PREFIX`) → per spec, honest `NOT PERFORMED` + standalone tool.
- `research/papers/paper_03_edge_provenance.md` existed (from Phase 4.2).

## Files that will be affected (only these)
`blackbox/ir.py` (A-minimal fields), `blackbox/cli.py` (populate evidence), `tests/test_phase43_edge.py` (new), `scripts/termux_validate.py` (new), `research/audits/phase-4.3/` (11 deliverables) + `research/papers/paper_03…` pointer. No Phase-4.1/4.2 content touched; `graph.py`/languages untouched.
