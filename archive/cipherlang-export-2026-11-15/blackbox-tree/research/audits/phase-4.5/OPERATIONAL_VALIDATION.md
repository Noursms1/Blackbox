# OPERATIONAL VALIDATION (Phase 4.5 — container leg, labelled)

All steps run **in this container** (Python 3.12.3). On-Termux steps are NOT PERFORMED (see device report). No user files were touched; fixtures are synthetic temp projects.

| Step | Result |
|------|--------|
| `pip install -r requirements.txt` (idempotent) | PASS — `pip check` clean (all pinned `==`) |
| CLI scan | PASS — demo 8 files, 19 symbols |
| Strict mode | PASS — demo becomes 0 symbols + `STRICT_BLOCKED` (files retained) |
| Timeout (`--timeout 15`) | PASS — hung file killed as `PARSE_ERROR/timeout`, file retained |
| Unicode + CRLF | PASS — `u.py` (Unicode) TREE_SITTER/OK; `c.py` (CRLF) REGEX/OK |
| JSON valid | PASS — `ir_version=1.0.0-phase3`, 8 files |
| Invalid file | PASS — malformed `bad.py` retained, no crash |
| Large dir (1000 files) | PASS — 1000 files in 7.79s (container) |
| Termux steps (all of the above on phone) | NOT PERFORMED — no phone run |

Results: `raw/regression.json` (engine fingerprints) + this table.
