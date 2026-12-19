# Termux Device Validation (Phase 4.3)

**Identity check (honest):** Android kernel `aarch64` + Python 3.12.3 + tree-sitter 0.26.0 `LANG 15/MIN 13` OK, but **Termux app NOT detected** (no `/data/data/com.termux` path, no `getprop`, no `TERMUX/PREFIX` env). Per spec this is **NOT PASS on Linux evidence**.

**Tool delivered:** `scripts/termux_validate.py` (standalone, runnable on a real phone). Run inside Termux:
```bash
python3 scripts/termux_validate.py
# writes research/audits/phase-4.3/raw/termux_validation_result.json (status RUNNING on Termux)
```
**Raw result (this session):** `{"is_termux_app": false, "status": "NOT PERFORMED"}` (see file). Size matrix (Small 10KB / Medium 100KB / Large 1MB / Max 2MB), 100/1000-file, timeout/hung/cleanup/memory/read-only/traversal/symlink/repeat — **all NOT PERFORMED on Termux** until the tool runs on the handset. Container timings are documented separately in `performance_report.md`, never mixed as Termux numbers.
