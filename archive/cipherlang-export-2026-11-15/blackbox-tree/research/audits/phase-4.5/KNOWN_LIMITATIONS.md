# Known Limitations (Phase 4.5 RC)

1. **No real Termux run** — tool hardened, result pending (see `DEVICE_ACCEPTANCE_REPORT.md`).
2. **No sandbox/RLIMIT** — static-only + size/time/symlink caps only; do not claim isolation.
3. **Accuracy beyond fixtures** — tuned fixtures 12/12 F1=1.0 + 2 stdlib files 92 symbols P=R=F1=1.0. No claim past those.
4. **Legacy is TIER_B** — Regex-derived, unmeasured provenance (labels, not confidence).
5. **Perf**: comment-heavy 1MB ~8s; 1000 files ~8s; 5MB+ caps (2MB/file, 5k/project).
6. **Edge provenance (A-minimal) delivered; Graph deferred** (Paper 03 only; no sym_edges provenance yet).
7. **REA design only** — not integrated, no code.
8. **Tracemalloc ≠ RSS** — peak memory is a Python-side lower bound.

## RELEASE_CHECKLIST (RC1)
- [x] 64/64 tests green (this session).
- [x] Demo/strict/timeout/Unicode/CRLF/JSON/invalid/large-container legs validated (container, not Termux).
- [x] Engine fingerprints match baseline; historic raws untouched.
- [x] Archive pruned (.venv/pycache/.git excluded); SHA256SUMS present.
- [ ] Real Termux matrix run by human (the one outstanding item).
- [ ] Signed tag/release publication (requires maintainer decision).
