# Termux Validation (Phase 4.8)

**Environment observed (this session):**
- Kernel: `Linux localhost 5.15.180-android13-8-o-g88bbcb96ee5e aarch64` — Android kernel, aarch64.
- Host: OpenCode Mobile Ubuntu on the user's Android phone (per system context). Direct Termux-shell identity could NOT be confirmed from inside the container (`/system/build.prop` inaccessible, `getprop` unavailable).
- Python: 3.12.3 (both system and `.venv`).
- Memory (this container): total 7,619 MB, available ~1,928 MB — low but sufficient; background-process reaping noted in project docs.

## Classification: **PARTIAL — NOT a full Termux field validation**
Tests were executed in the on-device container (above), which shares the kernel but not necessarily Termux's exact packaging. Results therefore **do not substitute for a Termux-Android handset run** — this file marks full field validation as **NOT PERFORMED** on the exact target matrix (Android version × Termux × storage) and records what WAS run:

| Check | Result |
|-------|--------|
| `pip install -r requirements.txt` (pre-built wheels, no native build) | ✓ already installed in `.venv`; `pip check` clean; versions match file |
| Grammar import + parse (8 langs) | ✓ `abi_status()['ok']=True`, 8/8 OK/TREE_SITTER (quality suite) |
| Small project (10 files) | ✓ 0.07s |
| Medium project (100 files) | ✓ 0.81s, 123 files/s |
| Large single file (1MB) | **timeout behaviour recorded** (see benchmark) — PASS as a *safety* result, not a speed result |
| Symlink/container quirks | ✓ none observed beyond documented skips |

## Reproducibility on Termux (untested here, procedure documented)
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m blackbox scan samples/demo -o out
.venv/bin/python -m blackbox scan . --strict --timeout 15 -o out-strict
```
Record: Android version (`getprop ro.build.version.release`), `uname -m`, free memory, and the above outputs before claiming field validation. Until then, no Termux-performance numbers are claimed in marketing/docs.
