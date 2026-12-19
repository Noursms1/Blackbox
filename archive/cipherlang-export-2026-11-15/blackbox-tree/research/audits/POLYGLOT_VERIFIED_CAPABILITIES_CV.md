# POLYGLOT Verified Capabilities CV

**Updated:** 2026-11-08T00:52Z (scheduler cycle + bidirectional report regenerations).
**Workspace:** `/tmp/polyglot_dry_run/` (isolated; no Blackbox/Sovereign modifications).
**Blackbox env:** `/root/projects/Blackbox/.venv` — Python 3.12.3, `tree_sitter 0.26.0`,
Node v24.21.0, OpenJDK 21.0.12.1, PHP 8.3.6, rustc (edt 2021), Go (vet).
**Engine:** `blackbox/transpiler/` (all 7 languages: python/js/java/php/rust/go + ts via js).

## Capability matrix

| Language | Detection | Parsing | AST | Modernization | Compile/Run | Unit Tests | Behavioral Tests | Status |
|---|---|---|---|---|---|---|---|---|
| Python | PASS | PASS | PASS (TREE_SITTER) | **PASS** (print→f-string, global→dataclass, hints) | PASS (py_compile) | PASS 6/6 | PASS (unittest) | **PASS** |
| JavaScript/TypeScript | PASS | PASS | PASS (TREE_SITTER) | **PASS** (var→let, require→import, bind/callback→arrow) | PASS (node --check / tsc) | PASS 8/8 | PASS (node --test) | **PASS** |
| Java | PASS | PASS | PASS (TREE_SITTER) | **PASS** (var, anon→lambda, foreach→stream, getFirst, text-block) | PASS (javac) | PASS 5/5 | PASS | **PASS** |
| PHP | PASS | PASS | PASS (TREE_SITTER) | **PASS** (array/list→[], strict-types header; mysql_* warned not rewritten) | PASS (php -l) | PASS 5/5 | PASS | **PASS** |
| Rust | PASS | PASS | PASS (TREE_SITTER) | **PASS** (mut-drop, unwrap-warn, type-annot) | PASS (rustc) | PASS 11 analyzer | PASS | **PASS** |
| Go | PASS | PASS | PASS (TREE_SITTER) | **PASS** (interface{}→any, err-handling flags) | PASS (go vet) | PASS 2 transpiler | PASS | **PASS** |

All 7 modernizations are **rule-based and conservative** (warn + skip on ambiguity, never
silent). `async/await` control-flow restructuring remains **NOT attempted** (warned, not faked).
See `BIDIRECTIONAL_ENGINE_REPORT.md` (latest cycle).

## Real-world validation — Django 1.11 (Python 2 codebase)

- **Source:** `git clone --depth 1 --branch 1.11` from GitHub into `/tmp/django_legacy/` (5,732 tree files, 2,398 Python files).
- **Full `blackbox scan --modernize`:** timed out at 300 s on the whole tree (scan-graph cost); chunked scanning + checkpoints fix this (see readiness report).
- **Direct modernize pipeline (measured):** 2,398 originals → 1,747 compiled OK, 651 failed/skipped → **pass rate 72.9%** (also duplicated `*.modern*` artifacts initially miscounted until cleaned).
- **Post-fix clean re-sample (400 `django/` files, `--allow-global-rewrite` ON):** 285/400 → **71.2%**. With `global-state` default OFF the rate did not exceed the 85% target — remaining failures are `REGEX_LIMITATION` (f-string over-conversion) and `METACLASS`/`PY2_BUILTIN` classes.
- **Strengths vs limits:** percent/py2-builtin rules handle the common 12% (`iteritems`→`items`, `xrange`→`range`, etc.); the long tail (multi-verb formats, zero-padding `%02d`, descriptors) needs a formatter using the AST, out of regex scope. Escalation filed.
