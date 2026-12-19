# Termux Validation (Phase 4.2)

**Environment (fresh, on-device container):** Android kernel `aarch64` 5.15.180-android13, Python 3.12.3, RAM 7,619 MB total / ~1,945 MB available, tree-sitter 0.26.0 ABI ok, 8 grammars. **Termux app identity: NOT OBSERVED** (no `/system/build.prop`, no `getprop`, no `/data/data/com.termux` path) — recorded as NOT PERFORMED for the true Termux matrix, not passed off.

## Matrix (Desktop Linux vs Android-container, separated)
| Cell | Linux Desktop | Android-container (this session) |
|------|---------------|----------------------------------|
| 10KB / 100KB / 1MB | — | — |
| 2MB file | — | — (exceeds 2MB cap → UNPARSED by design) |
| Multi-file (100) | — | 0.27s, 365 files/s |
| Failures (binary/malformed/traversal) | — | see security validation |

Raw environment: `raw/environment_phase4_2.json`. **Full Termux-app field validation: NOT PERFORMED** (needs Termux presence).
