# Phase-3 Execution Report — C1–C6 Closure + P1 Readiness

**Date:** 2026-11-06  
**Gate decision:** **A. ALL CONDITIONS SATISFIED** — may proceed to Phase 4 (see final comparison with condition list below).  
**Scope kept:** No Paper 02, no Graph Intelligence, no new languages, no out-of-P1 features.

## 1. Git status (before / after)
- Before: 3 commits (`c46c3e9`, `76d5257`, `1cd47e0`); untracked `blackbox/adapters/`, `docs/adr/`, `research/`; no tracked diffs.
- After: tracked diffs exist ONLY for Phase-3 edits (paper correction, ADR amendment, `report_md.py`, `cli.py`, `registry.py`, `base.py`, `adapters/__init__.py`). Previous work preserved; no file deleted; no project rebuilt.

## 2. Files modified / created
- Modified: `research/01_multi_language_intelligence.md` (C1), `research/README.md`, `research/architecture_decisions.md`, `docs/adr/0001-hybrid-tree-sitter-regex-ir.md`, `blackbox/adapters/base.py` (C6 fields + ABI helpers), `blackbox/adapters/registry.py` (C6 policy), `blackbox/adapters/__init__.py` (exports), `blackbox/cli.py` (P1), `blackbox/report_md.py` (provenance rendering).
- Created: `blackbox/ir.py` (C4), `requirements.txt`, `requirements-dev.txt` (C2), `tests/test_phase3.py` (C5), `docs/architecture/{ir-contract,provenance-policy,abi-compatibility}.md`, `docs/testing/phase-3-test-matrix.md`, this report.
- Unchanged by design: `graph.py` (legacy shape preserved; provenance carried via file dicts), `extract.py`, `languages.py`, `score.py`, `tests/test_blackbox.py`.

## 3. Dependencies (C2)
`requirements.txt` pins `tree-sitter==0.26.0` + 8 grammars + `fastapi==0.162.0`/`uvicorn==0.54.0`/`python-multipart==0.0.33`/`pydantic==2.14.3`. Verified: `pip check` clean; `tree_sitter.__version__ 0.26.0`, `LANGUAGE_VERSION=15`, `MIN=13`; grammar versions match `pip list` exactly. Termux steps: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` (no native build expected; if a wheel is missing, `abi_status()` reports it loudly per C6).

## 4. Architecture changes (P1)
`cli.scan(root, outdir, strict=False, allow_fallback=True, max_chars=2_000_000)` → `collect()` (symlink-safe) → `adapters.collect_facts()` → IR conversion (`to_ir_symbol` + `Dependency`) → legacy-shape dicts (graph-compatible) + provenance keys → `graph.build` (unchanged) → reports with `ir_version`, `strict_mode`, method/status breakdowns, and Markdown provenance + "أخطاء المحلل / fallback" section. Reports note: tiers are unmeasured; scores are risk estimates, not accuracy.

## 5. Conditions C1–C6
- **C1 (research correction):** Paper 01 header + Abstract + §7.2 + §8.2(E5) + §9/§13/§15 rewritten as Provenance Tier + Extraction Method (distinct axes); "no Ground Truth / no Precision / Recall" stated; 14 ids vs 8 wheels disambiguated. ADR + README + `architecture_decisions.md` aligned. Original results preserved (correction notice, append-only log).
- **C2 (dependencies):** Done (see §3). No floating versions (`==` everywhere).
- **C4 (IR freeze):** `blackbox/ir.py` frozen with four `ExtractionMethod` values, TIER_A/B/C, 5 ParserStatus values, required Symbol/Dependency fields, `validate_*` schema validation, legacy serializers. Doc: `docs/architecture/ir-contract.md`.
- **C6 (ABI policy):** `abi_status()` + `grammar_id()` + logging + `parser_errors` + strict/allow_fallback + retention. Verified by T5/T11 + CLI --strict smoke (legacy files STRICT_BLOCKED, 0 symbols, retained; python OK).
- **C3 (provenance integrity, adjunct):** Method+tier on every file/symbol/import; Markdown columns + JSON breakdowns; tests T3/T4/T8 assert it.
- **C5 (test suite):** See matrix + §6.

## 6. Tests (C5)
`python -m unittest discover -s tests -v` → **21/21 OK** (6 legacy + 15 Phase-3: T1–T5, T8, T9, T11, regression, malformed, unknown, missing-grammar, traversal/symlink, strict-CLI). Each test asserts Input/Expected/Actual/Pass in code (no mocks on integration paths).

## 7. Verification gate (actual outputs)
- Unit+integration: `discover` 21 OK (above).
- Legacy suite: 6 OK.
- CLI smoke (demo): 8 files, 164 LOC, 21 symbols, `REGEX:8 / FALLBACK:8`; JSON/MD carry method+tier+status+adapter_id; Markdown lists fallback per file.
- CLI strict smoke: 8 files retained, all `STRICT_BLOCKED`, 0 symbols; python tier still `TREE_SITTER/TIER_A/OK` in mixed fixture.
- Termux checks: `Python 3.12.3`, `tree-sitter 0.26.0`, `pip check` clean. Full ARM-handset run still required as a field check (noted as residual risk, not hidden).

## 8. Performance / resource limits (§9)
Enforced: per-file `max_chars=2_000_000` (UNPARSED + error, retained), `_MAX_FILE=2_000_000` bytes, `_MAX_PROJECT_FILES=5_000`, `followlinks=False` + symlink skip + root confinement in `collect()`, per-file try/except (one bad file never stops the scan). Known residual: no wall-clock timeout yet; no `O(n²)` hot-path fix beyond existing `registry.py` scan (documented, not hidden — Paper 03 will own graph efficiency).

## 9. Residual risks
1. ABI drift if someone upgrades a grammar without updating `requirements.txt` (mitigated by `abi_status()` check + `grammar_id()` audit trail).
2. `graph.py` first-hit name matching still heuristic (Paper 03 scope; provenance now visible so it cannot be mistaken for ground truth).
3. ARM Termux wheel re-verification on a real handset pending.
4. No Ground Truth → no measured accuracy; all tier numbers remain labels until a fixture corpus exists.

## 10. ADR-0001 status
Flipped in this phase: **Proposed + Conditions → Accepted (Phase-3 verified)** per `docs/adr/0001-hybrid-tree-sitter-regex-ir.md` §Status (reviewer: Phase-3 execution, 2026-11-06). Conditions C1–C6 verified by §5–§8 evidence above.

## 11. Gate
**A. ALL CONDITIONS SATISFIED.** Phase 4 may start (graph/dependency intelligence from IR). No further claim is made beyond the evidence above.
