# FINAL RELEASE DECISION (2026-11-07)

## Gate
| # | Criterion | Status | Evidence |
|---|-----------|--------|----------|
| 1 | Real Termux matrix run & PASS | **NOT VERIFIED** | no Termux app in this environment; validator `ENVIRONMENT_UNVERIFIED` |
| 2 | Regression 64/64 + engine unchanged | **PASS** | `discover`=64/64 OK; `git diff`| null for graph/languages/extract |
| 3 | RC1 archive integrity (SHA/tar/traversal/extract/run) | **PASS** | `RC1_INTEGRITY.md` table |
| 4 | Clean install | **PASS** | `CLEAN_INSTALL.md` |

## Decision: **CONDITIONALLY READY**

**Why not A:** Criterion 1 is undone by evidence (no phone run). The spec forbids A without real-device success, so A is withheld despite everything else being verified.

**Next physical step (single command on a real phone inside Termux):**
```bash
python3 scripts/termux_validate.py
# → paste research/audits/phase-4.4/raw/device_*.json back for the A/B final
```
