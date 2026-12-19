# Security Validation (Phase 4.6)

All tests real (`tests/test_phase4_security.py`, 9 tests). No source file was executed at any point — only parsed as bytes/text.

| Vector | Test | Configuration | Result |
|--------|------|---------------|--------|
| Path traversal (`../`) | `test_path_traversal_scan` (symlink → /etc/hostname) | `collect()` confinement (`relative_to(root)` + skip) | ✓ skipped, scan continued |
| Symlink escapes | `test_path_traversal_scan` + `test_path_traversal_and_symlink` (Phase 3) | `followlinks=False` + `is_symlink()` skip | ✓ not in report |
| Recursive dirs | `test_deep_dir_traversal` (30 levels) | depth-unbounded walk but capped at 5000 files | ✓ terminated, leaf found |
| Malformed source | `test_malformed_no_crash` (bad.py binary) + quality/malformed fixture | errors recorded, file retained | ✓ no raise |
| Extremely large files | `test_large_file_capped` (100k lines, cap 1000) | `max_chars` cap → UNPARSED + `resource_limit` | ✓ retained with error, not dropped |
| Binary files | `test_binary_file_no_exec` | text read with `errors="ignore"`, parse only | ✓ no execution, status recorded |
| Invalid encodings | `test_invalid_encoding_no_crash` | same | ✓ no raise |
| Parser crashes / hangs | `test_timeout_kills_hung_parse` (200KB comment file, isol. 5s) | subprocess kill → PARSE_ERROR/timeout | ✓ killed at 5.02s (vs 24s in-process) |
| Resource exhaustion | per-file 2MB cap, project 5k cap, no per-file os resource | caps enforced in `collect()` + registry | ✓ (see limits doc) |

## Limits enforced (summary)
- **File:** 2 MB bytes, 2,000,000 chars (`_MAX_FILE`, `MAX_TEXT_CHARS`).
- **Project:** 5,000 files (`_MAX_PROJECT_FILES`).
- **Time:** subprocess isolation `--timeout SEC` (true wall-clock kill; default **off** for in-process speed — documented tradeoff; see `resource-limits.md`).
- **Outputs:** writes confined to `outdir` (constant filenames); no per-file path joins; no execution of scanned code anywhere in the pipeline.

## Failures philosophy (verified)
Every failed file stays in `result["files"]` with `parser_status` + `parser_errors` + notes, surfaces in Markdown "أخطاء المحلل / fallback", and is counted in the summary breakdown. Tested by strict + malformed + traversal tests.
