# OUTPUT SCHEMA (Phase 4.4.1)

Validated against the four current raw files:

| File | Valid JSON? | `status` | Fingerprint | Timestamp | Duration | Error detail | Missing-results handling |
|------|-------------|----------|-------------|-----------|----------|--------------|--------------------------|
| `device_environment.json` | ✓ | NOT PERFORMED | arch+python+abi | **✗ none** | **✗ none** | note present | — |
| `device_benchmark.json` | ✓ | NOT PERFORMED | **✗ none** | **✗** | **✗** | note present | empty arrays |
| `device_quality.json` | ✓ | NOT PERFORMED | **✗** | **✗** | **✗** | note present | — |
| `device_security.json` | ✓ | NOT PERFORMED | **✗** | **✗** | **✗** | note present | — |

**Required schema (for approval):** every file must carry `{status, timestamp(ISO-8601 UTC), device:{arch, python, tree_sitter, grammars}, tests:[{name, status:PASS|FAIL|NOT PERFORMED, seconds, evidence|failure_reason}]}`. Current outputs satisfy only JSON-validity + NOT-PERFORMED honesty; the richer fields are missing (→ TOOL REJECTED, not engine fault).
