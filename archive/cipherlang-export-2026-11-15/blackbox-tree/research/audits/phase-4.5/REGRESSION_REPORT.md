# REGRESSION REPORT (Phase 4.5)

- **Baseline (pre-run):** 64/64 OK.
- **After (this session):** **64/64 OK** (`python -m unittest discover -s tests`).
- **Engine proof:** `sha256sum` of `blackbox/ir.py`, `adapters/base.py`, `adapters/registry.py`, `adapters/timeout.py`, `blackbox/cli.py` matches `raw/baseline.json` (before/after equal). `git diff` null for `graph.py`/`score.py`/`languages.py`/`extract.py` (engine untouched beyond pre-existing P1 wiring).
- Any failure would have been reported with the failing test id; there were none.
