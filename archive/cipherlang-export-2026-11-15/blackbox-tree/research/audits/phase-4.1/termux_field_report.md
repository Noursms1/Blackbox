# Termux Field Report (Phase 4.1)

**Environment observed (fresh):**
- Arch: `aarch64` (`uname -m`).
- Kernel: `Linux 5.15.180-android13-8-o-g88bbcb96ee5e` (Android).
- Python: 3.12.3 (system + `.venv`).
- RAM (container): 7,619 MB total, ~1,945 MB available; swap 3.4GB used.
- Android version / Termux version: **NOT OBSERVED** (no `/system/build.prop`, no `getprop`, no `/data/data/com.termux` path in container).
- Tree-sitter: 0.26.0 `LANG 15/MIN 13`, 8 grammars OK (`abi_status ok=True`). CLI: ✓.

**Classification: PARTIAL.** Tests ran in the on-device container (same kernel, not the Termux app). Not a Termux-app result; no Desktop numbers passed off as Termux.

| Test | Fresh result |
|------|--------------|
| A small Python (1 file) | TREE_SITTER 0.034s ✓ |
| B medium JS (5 files) | TREE_SITTER 0.025s? re-measured 0.025–0.038s, 15 symbols ✓ (js-alias fix live) |
| C polyglot (py+java+cbl) | 2×TREE_SITTER+1×REGEX 0.024s ✓ |
| D comment-heavy (5000) | OK 0.034s ✓ |
| E large + isolated timeout | OK 0.698s; hung→timeout path proven separately ✓ |
| F symlink dir | only `real/a.py`, no escape ✓ |

Full Android×Termux matrix remains **NOT PERFORMED** (needs the handset job).
