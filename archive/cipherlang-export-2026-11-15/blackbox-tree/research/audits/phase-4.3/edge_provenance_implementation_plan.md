# Edge Provenance Implementation Plan (Paper 03 — A-minimal)

**Date:** 2026-11-06 · **Chosen design:** A. Inline enriched `Dependency`/`Symbol` (additive, IR-compatible, no service, no Graph). B deferred; C rejected (edit-fragile — see Paper 03).
**Scope lock:** fields only (10 fields). No Graph, no new languages, no analysis logic, no API break (all new fields optional, default `None`). Analysis results (names/ranges/tier/status) MUST NOT change — only metadata is added.

## Field mapping (exactly the 10 required)
| Field | Source | Type |
|-------|--------|------|
| `source_id` | derived: `"{source_path}::{name}::{start_byte}::{end_byte}"` | str (stable for same content) |
| `content_hash` | SHA-256 of file bytes | str hex |
| `source_path` | = `source_file` (alias for clarity; kept separate per spec) | str |
| `start_byte` / `end_byte` | UTF-8 **byte** offsets of the symbol/edge span | int |
| `start_line` / `end_line` | 1-based lines (existing) | int |
| `evidence_type` | `symbol` or `import` (kind-mapped) | str |
| `parser_name` | e.g. `tree-sitter-python`, `regex` | str |
| `parser_version` | e.g. `0.25.0/TSTree@0.26.0`, `v3` | str |

Stability rules: node ids **never** used as identity (recomputed per run); `source_id` depends on content bytes; byte offsets are UTF-8 (multibyte chars count >1 byte); CRLF preserved (offsets are absolute bytes, lines split on `\n` — `\r` belongs to the previous line's bytes).

## Change plan (minimal files)
1. `blackbox/ir.py` — add 10 fields (optional, default `None` except `evidence_type` default) to `Symbol` + `Dependency`; extend `validate_*` only for the happy path (when present, byte order sane); add `line_byte_offsets(text)` + `byte_offset_for_line(text, line, col=1)` helpers (UTF-8 byte-accurate, CRLF-safe).
2. `blackbox/cli.py` — compute `content_hash(file bytes)` once per file; compute byte offsets for symbols via line starts; populate evidence fields on IR symbols + import `Dependency` objects (byte span = first-occurrence search of the import target in the file, else `0..size` with no failure). No change to graph/score/report shapes (they read legacy dicts; evidence rides in `files[]` extras).
3. `tests/test_phase43_edge.py` — 13 cases (below). No existing test modified except adding new assertions (backward compat suite must stay green).

## Verification
Byte-offset correctness (UTF-8/CRLF/Unicode), stability (same content → same ids; 1-char insert shifts only downstream offsets), duplicates (identical spans flagged, kept), overlap (ranges cross-check), parser errors preserved, missing/empty files retained, invalid range rejected, version bump in `IR_VERSION`? **Not bumped** (additive optional fields are non-breaking per IR policy; document as `1.0.0-phase3 + evidence10`).

## Risks if unsafe
If a byte-offset computation ever disagrees with source bytes, validation (`validate_*`) will reject the fact (fail loud) rather than emit a wrong span. No silent fallback.
