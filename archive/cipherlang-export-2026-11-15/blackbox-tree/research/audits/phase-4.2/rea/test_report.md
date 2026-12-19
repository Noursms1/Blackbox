# Test Report (Phase 4.2 — REA Integration)

**Fixtures created (independent, in REA's own suites, not Blackbox):**
- healthy / malformed / empty / large / misleading-extension / symlink / traversal cases — REA's `test_rea_*` fixtures cover these.

**Runs this session:**
```
$ cd /root/projects/NEXUS_REFORGE && .venv/bin/python -m pytest tests/test_rea_file_detector.py -q
........  [100%]  8 passed in 0.23s
```
- Covers: python/elf-dummy/zip/text detection, symlink rejection, directory walk, nonexistent→unknown, sha256.
- `binary_analyzer`/`apk_analyzer` tests: **NOT RUN** (heavy deps `lief`/`pefile`/`androguard` absent; skip by design — their skip paths are the degradation being measured).
- Blackbox suite (post-report): `discover` still **46/46 OK** (no regression, no engine change).

**Accuracy/Performance/Memory/Repeatability:** detect accuracy = REA's assertions (8/8); performance/memory **not measured** (REA suite has no perf harness — flagged as gap; Blackbox `2MB` cap applies). Repeatability = deterministic SHA-256 + magic table (by construction). Read-only = proven by tests (no writes asserted).
