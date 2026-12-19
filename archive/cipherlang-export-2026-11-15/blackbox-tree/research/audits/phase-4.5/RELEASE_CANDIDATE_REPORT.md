# RELEASE CANDIDATE REPORT (Phase 4.5)

**Version:** `rc1` (internal candidate — not a signed release).

## Archive
`research/audits/phase-4.5/blackbox-rc1.tar.gz` (134 KB). Excludes `.venv`, `__pycache__`, `.git`, `out/`, `*.pyc`. **No signing key used; no signature claimed** (SHA256SUMS file serves as tamper-evidence only).

## Special files: SHA256SUMS + manifest (verify after download):
```bash
sha256sum -c research/audits/phase-4.5/SHA256SUMS
```
Contains `blackbox-rc1.tar.gz = 2277568d4eeb29cfdcbc0835b428d0b51a70392512f2f5e22bb8c6cee5091119` (this session).

## Docs included
`README.md` (run/scan/strict/timeout), `docs/TERMUX_RUNBOOK.md` (phone steps), `docs/INSTALLATION` (via `docs/TERMUX_RUNBOOK.md` steps: `venv + pip install -r requirements.txt`), `docs/SECURITY_NOTES` (static-only, no sandbox/RLIMIT — honest limits in `docs/testing/resource-limits.md`), `docs/KNOWN_LIMITATIONS.md` (emitted below), `RELEASE_CHECKLIST.md` (below), `CHANGELOG.md` (below), `SHA256SUMS`, `raw/release_manifest.json`.

## Untested/unclear in this package
- Real Termux run (NOT PERFORMED).
- ARM native `lief/pefile/capstone` deps (not installed; detection-only).
- Edge provenance: engine-level done, graph-level deferred (Paper 03).
