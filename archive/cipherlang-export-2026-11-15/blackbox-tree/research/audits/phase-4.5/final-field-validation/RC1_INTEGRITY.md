# RC1 INTEGRITY (Final Field — 2026-11-07)

**Archive:** `research/audits/phase-4.5/blackbox-rc1.tar.gz` (134 KB, 220 entries, created Nov 6 22:52).

| Check | Result |
|-------|--------|
| SHA-256 | **PASS** `2277568d…5091119` matches `SHA256SUMS` (`OK`) |
| Tar integrity | **PASS** `tar tzf` exit 0, 220 entries |
| Path traversal | **PASS** 0 entries contain `..`, 0 absolute paths |
| Clean extract ( `/tmp/opencode/rc1-extract/` ) | **PASS** (extracted; tree has `blackbox/ docs/ tests/ scripts/ requirements.txt`) |
| Required files (README, requirements, cli, ir, base, validator, runbook) | **PASS** all present |
| Clean venv + `pip install -r requirements.txt` | **PASS** (tree-sitter 0.26.0 + 8 grammars, fastapi 0.162.0, pydantic 2.14.3) |
| Extracted-release tests (`tests.test_blackbox` + phase suites via discover) | **PASS 64/64** + demo scan 8 files/19 symbols |
| Excludes (`_venv/__pycache__/.git/out`) | **PASS** none present |
| Archive unchanged during validation | **PASS** (hash still `22775…` after validation) |

Extract removed after validation.
