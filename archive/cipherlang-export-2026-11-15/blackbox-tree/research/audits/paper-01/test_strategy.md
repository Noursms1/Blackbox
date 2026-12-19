# Test Strategy — Paper 01 / ADR-0001 (tests to write BEFORE P1 merges)

**Status:** Planned, NOT run. No test below is claimed green. Existing suite: 6/6 smoke (E3, EXPERIMENTALLY_VERIFIED).

## Coverage matrix

| # | Category | Test (proposed name) | Inputs | Expected | Pass criterion |
|---|----------|----------------------|--------|----------|----------------|
| T1 | Unit | `test_ts_available_matrix` | 15 ids | 8 True / 7 False | exact match |
| T2 | Unit | `test_symbol_ranges_ts` | multi-line python/java/cs snippets (cf. `base.py` kinds) | kind/line/complexity/calls per AST tier | all fields present; calls ⊇ expected callees |
| T3 | Unit | `test_symbol_ranges_regex` | COBOL/VB6/Delphi snippets | kind ranges via heuristic; source=`heuristic` | source/confidence asserted |
| T4 | Integration | `test_collect_facts_provenance` | python file + cobol file | `source`/`confidence`/notes per tier; py=`ast`, cbl=`heuristic`+fallback note | provenance fields asserted |
| T5 | Integration | `test_imports_per_lang` | each TS lang's import form + legacy `COPY`/`uses`/`#include` | import entries with correct tier | per-lang asserts (8+7) |
| T6 | Regression | `test_demo_scan_snapshot` | `samples/demo` | 8 files / 164 LOC / 21 symbols (after P1, via adapters) | exact numbers or justified drift note |
| T7 | Regression | `test_cli_without_adapters_golden` | current cli path | existing report_md/json byte-shape | unchanged until P1 flips (guards accidental drift) |
| T8 | Fixtures | `test_multilang_fixtures_exist` | `samples/demo` + per-lang minimal fixtures | every claimed lang has ≥1 fixture | file existence + parse non-empty |
| T9 | Malformed | `test_malformed_no_crash` | binary garbage, truncated unicode, empty file, 10k-line minified JS, deep-nesting expr | returns `unparsed`/facts with `parser_errors`; process exits 0 | no exception escapes |
| T10 | Parser-compat | `test_abi_mismatch_explicit` | simulated newer grammar ABI vs runtime 0.26.0 | explicit error/warning, not silent mis-parse | error type/message asserted |
| T11 | Provenance | `test_no_tier_blending_in_report` | mixed py+COBOL scan (post-P1) | every file row carries `source`+`confidence`; graph edges carry tier | schema validation on JSON |
| T12 | Security | `test_size_and_traversal_limits` | giant file (>2MB), symlink loop fixture, `../` path fixture | file skipped/confined with error note; walk terminates | no OOM/loop; error recorded |
| T13 | Security | `test_secret_scrub_best_effort` | file embedding `AKIA…`-like token in comment | token redacted or flagged in report | scrub assertion (post-Paper-07) |
| T14 | Benchmark | `bench_parse_time_per_lang` | representative file per lang (5 runs) | timing report (not a pass/fail gate) | output recorded; perf regression flagged >2× |

## Run criteria

```bash
.venv/bin/python -m unittest discover -s tests -v   # target: all green
```

## Exit conditions before P1 merges

1. T1–T5, T8, T9, T11 green (provenance + malformed are P1 blockers).
2. T6 passes against the **adapters** path or records a justified drift.
3. T10 confirms ABI failure is loud (C6), not silent fallback.
4. T12 passes for at least size + traversal bounds.

*T7, T13, T14 are non-blocking but tracked. No test may be "fixed" by editing expectations without documenting the behavior change.*
