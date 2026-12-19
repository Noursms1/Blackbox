# Resource Limits (Phase 4/Phase 3)

| Limit | Default | Enforcement point | Failure mode |
|-------|---------|-------------------|--------------|
| Max file size | 2,000,000 bytes | `cli._MAX_FILE`, registry `max_chars` | `UNPARSED` + `resource_limit` error, file retained |
| Max project files | 5,000 | `cli.collect` | walk stops, WARNING logged |
| Follow symlinks | forbidden | `os.walk(followlinks=False)` + symlink skip | entry skipped, WARNING |
| Path confinement | root-bound | `resolve().relative_to(root)` | entry skipped, WARNING |
| Per-file parse time | `--timeout SEC` (0 = off) | `adapters/timeout.py` subprocess kill | `PARSE_ERROR/timeout`, file retained |
| Depth | unbounded walk (30+ tested) | — | no forced depth cap; 5k file cap is the backstop |
| Memory | tracemalloc-measured in benchmarks; no hard RLIMIT | — | documented gap (Android `setrlimit` not available) |

**Recommended pilot defaults:** `blackbox scan <dir> --timeout 15` for projects with unknown comment density; `--strict` when only TREE_SITTER facts are acceptable.
**Honesty rule:** timeout=0 (default) means *no* wall-clock guarantee — reports for in-process runs must not claim timeout protection. The CLI summary prints mode implicitly via `PARSE_ERROR/timeout` entries when isolation is used.
