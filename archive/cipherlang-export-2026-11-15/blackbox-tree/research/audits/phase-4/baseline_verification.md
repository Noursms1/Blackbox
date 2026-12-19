# Baseline Verification (Phase 4.1)

**Date:** 2026-11-06 · **Method:** live `git status`, `git log`, `find`, `pip list`, re-running suites. No fix applied before this snapshot.

## Git & tree
- `git log`: 3 commits (`c46c3e9`, `76d5257`, `1cd47e0`).
- `git status --porcelain`: `M cli.py`, `M report_md.py`; untracked `blackbox/adapters/`, `blackbox/ir.py`, `docs/adr/`, `docs/architecture/`, `docs/testing/`, `requirements*.txt`, `research/`, `tests/test_phase3.py`. Phase-3 work was never committed (consistent with all prior reports).
- Tracked diff is limited to the P1 files; `graph.py`/`score.py`/`languages.py`/`extract.py`/`test_blackbox.py` untouched.

## Files re-verified
| Item | Status |
|------|--------|
| `blackbox/ir.py` | EXISTS — `ExtractionMethod` 4 values, `ProvenanceTier` A/B/C, validators, serializers |
| Adapters registry (`registry.py`) | EXISTS — `collect_facts(..., strict, allow_fallback, max_chars)`, C6 logging + `parser_status` |
| Tree-sitter integration (`base.py`) | EXISTS — 8 grammars; `abi_status()`; `grammar_id()` (cached Phase 4) |
| Regex fallback | EXISTS — `legacy_iter_symbol_ranges` + `_regex_facts`; dedup-by-name fix (Phase 4) |
| ABI | `tree-sitter 0.26.0`, `LANGUAGE_VERSION=15`, `MIN=13`; 8 grammar versions match `requirements.txt` |
| CLI integration | EXISTS — `scan(strict, allow_fallback, max_chars, timeout_sec)`; `--strict`/`--timeout` flags |
| Markdown/JSON | EXISTS — provenance columns + "أخطاء المحلل / fallback" section; JSON carries method/tier/status/adapter |
| Requirements | `requirements.txt` + `requirements-dev.txt` present; `pip check` clean |
| Test suite | **21/21 before fixes, 33/33 after Phase-4 additions** (see below) |

## Test comparison (previous vs current)

| Suite | Phase-3 report claimed | Phase-4 baseline re-run | Delta |
|-------|------------------------|------------------------|-------|
| `tests/test_blackbox.py` | 6/6 OK | 6/6 OK | none |
| `tests/test_phase3.py` | 15/15 (in 21 total) | 15/15 **initially**, then 1 regression after dedup fix (demo 21→18) → fixed to 18, back to OK | corrected expectation (old 21 double-counted Delphi duplicates) |
| After Phase-4 additions | — | 33/33 OK (`test_phase4_quality` 3 + `test_phase4_security` 9 + 21 legacy) | +12 new tests |

No hidden failures. One real regression was found and fixed (cpp `field_identifier` + Delphi dedup) with rationale recorded in `extraction_quality_report.md`.

## Risks of rollback
The untracked `adapters/`+`ir.py`+`research/` set is the only copy (no commit). Removing it reverts to the MRI extract path and loses provenance. Recommendation: commit before any larger Phase-5 work (release gate).
