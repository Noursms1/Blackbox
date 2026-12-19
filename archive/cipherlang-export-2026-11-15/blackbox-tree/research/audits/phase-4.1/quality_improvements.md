# Quality Improvements (Phase 4.1 — re-measured)

Ground Truth **unchanged** (no editing to force passes). Harness `tests/test_phase4_quality.py` → `raw/quality_phase4_1.json` (refreshed).

| Language | Before P/R/F1 | After P/R/F1 | Cause |
|----------|---------------|--------------|-------|
| C | 1.00/1.00/1.00 | 1.00/1.00/1.00 | — |
| C++ | 1.00/1.00/1.00 | 1.00/1.00/1.00 | `field_identifier` declarator (Phase 4) |
| C# | 1.00/1.00/1.00 | 1.00/1.00/1.00 | — |
| Java | 1.00/1.00/1.00 | 1.00/1.00/1.00 | — |
| JavaScript | 1.00/1.00/1.00 | 1.00/1.00/1.00 | CLI `js`→grammar alias bug (found via Termux B rescan; not visible to direct-lid unit tests) |
| PHP | 1.00/1.00/1.00 | 1.00/1.00/1.00 | — |
| Python | 1.00/1.00/1.00 | 1.00/1.00/1.00 | string/comment negatives still exact |
| TypeScript | 1.00/**0.60**/0.75 | **1.00/1.00/1.00** | `abstract_class_declaration`+`interface_declaration` in `cls`; `abstract_function_signature` in `fn` |
| COBOL | 1.00/1.00/1.00 | 1.00/1.00/1.00 | — |
| VB6 | 1.00/1.00/1.00 | 1.00/1.00/1.00 | — |
| Delphi | 1.00/1.00/1.00 | 1.00/1.00/1.00 | dedup-by-name (Phase 4) |
| Fortran | 1.00/**0.50**/0.67 | **1.00/1.00/1.00** | `program` alternative in defs |

**§5 cases:** existing-failure (TS recall .6, Fortran .5 pre-fix) → corrected (now 1.0) → negative (`ghost`/`fake`/`Child` absent; COMMAND-`PERFORM` not a symbol) → regression (demo 18→19 = GRID addition, reviewed). **Source locations verified** (e.g. Calculator 5–14, `__init__` 8–9, nested `inner` 25–26). **Expansion note:** fixtures still small/tuned; nested + multiline + malformed covered (negative strings/comments, multiline calls in fixtures). F1=1.0 remains "matches tuned expectations", not production accuracy.
