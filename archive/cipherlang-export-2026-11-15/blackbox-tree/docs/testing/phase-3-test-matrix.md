# Phase-3 Test Matrix (T1–T5, T8, T9, T11 + negatives)

Suite: `python -m unittest discover -s tests -v` (stdlib; no mocks for integration paths).

| ID | Test | Input | Expected | Actual (2026-11-06) | Pass |
|----|------|-------|----------|---------------------|------|
| T1 | IR schema validation (`test_t1_ir_schema_validation`) | valid + empty-field Symbol | valid passes, empty raises ValueError | as expected | ✓ |
| T2 | Extraction-method enum (`test_t2_extraction_method_validation`) | — | exactly 4 members + legacy coerce | as expected | ✓ |
| T3 | Provenance propagation (`test_t3_provenance_propagation`) | python snippet via `collect_facts` | all symbols `source=ast`, status OK, `ts-python@…` | as expected | ✓ |
| T4 | Regex fallback labelling (`test_t4_regex_fallback_labeling`) | COBOL snippet | status FALLBACK, symbols `heuristic`, fallback note, `regex-…` adapter | as expected | ✓ |
| T5 | ABI failure visibility (`test_t5_abi_failure_visibility`) | `abi_status()` + oversize collect | abi ok, 8 grammars listed; oversize → UNPARSED + resource_limit error | as expected | ✓ |
| T8 | CLI integration (`test_t8_cli_adapter_integration`) | temp proj (py+cobol+empty+txt) | py TIER_A/OK, cobol TIER_B/FALLBACK, empty retained, txt ignored | as expected | ✓ |
| T9 | Legacy handling (`test_t9_legacy_handling`) | `ts_available` matrix + COBOL facts | python True / cobol False; legacy never TIER_A | as expected | ✓ |
| T11 | Strict mode (`test_t11_strict_blocks_fallback` + `test_strict_cli_retains_files`) | cobol strict + CLI strict scan | STRICT_BLOCKED, 0 symbols, file retained; python strict still OK | as expected | ✓ |
| REG | Demo regression (`test_regression_demo`) | `samples/demo` | 8 files, 164 LOC, 21 symbols, all REGEX/FALLBACK | as expected | ✓ |
| MAL | Malformed (`test_malformed_no_crash`) | binary-ish `bad.py` | no raise; file retained | as expected | ✓ |
| UND | Unknown language (`test_unknown_language_no_crash`) | `weird.zzz` | no raise; ignored (3 files) | as expected | ✓ |
| MSG | Missing grammar (`test_missing_grammar_strict`) | cobol non-strict | status ≠ OK, adapter `regex-…` (loud, not silent) | as expected | ✓ |
| PTR | Traversal/symlink (`test_path_traversal_and_symlink`) | symlink → /etc/hosts | skipped, no crash, not in report | as expected | ✓ |
| OLD | Legacy suite (`tests/test_blackbox.py`) | smoke tests | 6/6 OK | 6/6 OK | ✓ |

**Totals:** 21 tests (6 legacy + 15 Phase-3) — **21/21 OK**.

## Verification commands (Phase-3 gate)

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m unittest tests.test_blackbox
.venv/bin/python -m blackbox scan samples/demo -o /tmp/bb-p1
.venv/bin/python -m blackbox scan samples/demo -o /tmp/bb-p1s --strict
.venv/bin/python -c "from blackbox.adapters import abi_status; print(abi_status())"
```
