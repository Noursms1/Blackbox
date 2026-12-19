# Security & Failure Validation (Phase 4.2)

All real (`tests/test_phase4_security.py` + `test_phase42` suites; 46 total tests pass).

| Vector | Test | Result |
|--------|------|--------|
| Path traversal (symlink→outside) | scan skips, returns only real file | ✓ |
| Symlink dir escape | only `real/a.py` in report | ✓ |
| Malformed / binary / invalid encoding | retained with recorded status, no crash, no raise | ✓ |
| Parser crash / child crash | PARSE_ERROR + cause retained | ✓ |
| Hung subprocess | killed at budget (5s/0.001s cases), reaped | ✓ |
| Repeated failures | sequential isolation all OK | ✓ |
| Temp cleanup | subprocess reap per call; scan outputs confined to outdir | ✓ |
| Resource exhaustion | size caps (2MB/file, 5k/project) + timeout; **no RLIMIT claimed** | ✓ |

**Limits honestly stated:** file/project/wall-clock limits are real; there is **no sandbox, no cgroup memory limit, no process namespace isolation** (not implemented, not claimed).
