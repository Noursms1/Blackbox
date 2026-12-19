# Regression Report (Phase 4.3)

- **Before:** 46/46 OK (6 legacy + 15 Phase-3 + 13 Phase-4.x).
- **Mid-run findings (fixed, documented):** (1) `_sb/_eb` indentation miss in `cli.py` (IndentationError → fixed, not hidden); (2) `source_id` initially omitted `content_hash` (modified-source test caught it → included). Both were real failures that were fixed rather than edited away in tests.
- **After:** **54/54 OK** (46 + 8 new `test_phase43_edge.py`). No unexplained regression. Demo scan identical (19 symbols, REGEX/FALLBACK) before/after the evidence change.
