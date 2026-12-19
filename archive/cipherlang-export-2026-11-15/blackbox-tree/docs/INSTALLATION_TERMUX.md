# Installation on Termux ARM64 (Phase 4.5)

## Environment (verified on this host)
- Python 3.12.3, Android kernel aarch64, tree-sitter 0.26.0 `LANG 15/MIN 13`, 8 grammars (exact versions in `requirements.txt`).
- **Termux app NOT detected in this container** (no `/data/data/com.termux`, no ENV) → real-device field run is **pending** (see `scripts/termux_validate.py`).

## Steps (first time on phone)
```bash
pkg install -y python3
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -c "import tree_sitter, tree_sitter_python, tree_sitter_javascript, tree_sitter_java; print('OK')"
python3 scripts/termux_validate.py   # writes research/audits/phase-4.4/raw/device_*.json
python3 -m blackbox scan samples/demo -o out/
```
Equivalent steps for Mac/Linux live in `docs/INSTALLATION.md`.

## Verify environment + matrix
`documents/TERMUX_RUNBOOK.md` lists the device matrix (Android fp, Python, tree-sitter, grammars, filesystem/symlink, subprocess/timeout, resources).
- All PASS only if every reported item has `evidence` (schema-enforced in 4.4.2).
- If Termux unavailable → writes NOT PERFORMED (honest; matrix blocked until a phone is provided).

## Known ARM pitfalls (already handled)
- No native rollback (prebuilt wheels exist for `aarch64` in the pinned versions; `abi_status()` reports OK).
- Memory: keep `--timeout 15` for unknown comment density (quadratic parse only for `python` grammar without blanking; blanking is on in `parse_with_ts`).
