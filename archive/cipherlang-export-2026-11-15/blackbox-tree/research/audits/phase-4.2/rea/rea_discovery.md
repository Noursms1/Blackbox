# REA Discovery (Phase 4.2 — REA Integration)

**Date:** 2026-11-06 · **Method:** live filesystem + git inspection + running REA's own tests. No integration code written.

## REA exists (do not assume — verified)
- **Location:** `/root/projects/NEXUS_REFORGE/core/reverse_engineering/` (REA kernel embedded in NEXUS REFORGE v0.4), **not** in Blackbox repo.
- **Modules (11):**
  - `file_detector.py` (218L) — magic bytes + extension; ELF/PE/APK/DEX/ZIP/shebang/images; rejects symlinks; `SHA-256` present downstream.
  - `binary_analyzer.py` (219L) — ELF/PE/SO/DLL via `lief`/`pefile`/`capstone` (all **optional imports**; degradation to strings/metadata if missing — see below).
  - `apk_analyzer.py` (156L) — APK/DEX via `androguard` (optional).
  - `evidence_collector.py` (103L) — classifies `ORIGINAL/EXTRACTED/DECOMPILED/RECONSTRUCTED/INFERRED/GENERATED`.
  - `report_generator.py` (267L), `structure_recovery.py`, `schema_inferrer.py` (433L), `execution_store.py` (211L), `execution_cli.py`, `run_rea.py`, `adapters/`.
- **Tests (6 files, `tests/test_rea_*.py`):** file_detector, binary_analyzer, execution_store, report_generator, security, spr_bridge.
- **Verification this session:** `tests/test_rea_file_detector.py` → **8/8 passed** (stdlib-only path). `lief/pefile/capstone` **NOT installed** in Blackbox `.venv` → deep binary analysis degrades (graceful `errors=[…]` + strings), does not crash. `androguard` likewise absent.

## BLACKBOX (this repo)
- Static source engine: `blackbox/adapters/` (tree-sitter 8 langs + Regex fallback), `ir.py`, `cli.py`, `graph.py`, `extract.py`, `languages.py`, `metrics.py`. Text/source only — **no binary handling at all** (magic-byte detection absent).
- Overlap: **one natural seam** — `cli.collect()` detects language by extension only and `languages.detect_by_content` reads text. A detector for binary/legacy-on-disk files has **zero overlap** (nothing to conflict; hooks cleanly).

## What's missing in both
- Neither side owns binary hash+fingerprint for blobs (file_detector half-does via magic; evidence_collector carries hashes) — a thin hashing layer completes it.
- Neither side scans ARM (.so/.apk) on Termux — atomic plugins forbid assumptions; design puts ARM as detection-only (not deep analysis) until ARM-native deps verify.
