# Experiment Reproducibility Cards — E1–E5 + Audit Re-runs

**Environment (observed 2026-11-06):** `Python 3.12.3 /usr/bin/python3`, `.venv/bin/python` (3.12), repo `/root/projects/Blackbox`.  
**Rule:** No result substituted. "Actual Output" below is the live audit re-run.

---

## E1 — Package inventory

- **Experiment ID:** E1
- **Research Question:** Which parsing/API runtimes are actually installed?
- **Environment:** `.venv`; pip list.
- **Input:** installed wheels.
- **Procedure:** `.venv/bin/pip list | grep -E "tree-sitter|fastapi|uvicorn|pydantic"`
- **Expected (Paper 01):** `tree-sitter 0.26.0`, 8 grammars, `fastapi 0.162.0`, `uvicorn 0.54.0`, `pydantic 2.14.3`
- **Actual (audit re-run):** identical lines observed (8 grammars: c 0.24.2, c-sharp 0.23.5, cpp 0.23.4, java 0.23.5, javascript 0.25.0, php 0.25.1, python 0.25.0, typescript 0.23.2; fastapi 0.162.0; uvicorn 0.54.0; pydantic 2.14.3)
- **Evidence:** shell transcript in audit run.
- **Limitations:** Inventory ≠ ABI compatibility proof; `.venv` arch (x86/arm64) not asserted.
- **Reproduction:** `.venv/bin/pip list`
- **Class:** **EXPERIMENTALLY_VERIFIED**

## E2 — `ts_available()` probe

- **Experiment ID:** E2
- **RQ:** Which languages use AST vs Regex fallback?
- **Procedure:** `.venv/bin/python -c` importing `ts_available` over 15 ids.
- **Expected:** True 8 modern; False 7 legacy.
- **Actual:** `python,javascript,typescript,php,java,c,cpp,csharp=True`; `cobol,vb6,asp,delphi,foxpro,fortran,powerbuilder=False` — matches exactly.
- **Limitations:** Boolean only; does not measure extraction quality.
- **Repro:** `.venv/bin/python -c "from blackbox.adapters import ts_available; …"`
- **Class:** **EXPERIMENTALLY_VERIFIED**

## E3 — Unit tests

- **Experiment ID:** E3
- **RQ:** Do existing tests pass unchanged?
- **Procedure:** `.venv/bin/python -m unittest tests.test_blackbox`
- **Expected:** 6/6 OK.
- **Actual:** `Ran 6 tests — OK` (plus scan preamble lines from test's own `scan()` calls). Matches.
- **Limitations:** Smoke tests only; no provenance/fixture assertions (quality gate in Test Strategy).
- **Class:** **EXPERIMENTALLY_VERIFIED**

## E4 — CLI demo scan

- **Experiment ID:** E4
- **RQ:** Does the (legacy-regex) CLI analyse `samples/demo`?
- **Procedure:** `.venv/bin/python -m blackbox scan samples/demo -o /tmp/bb-audit-out`
- **Expected:** 8 files, 164 LOC, 21 symbols, COBOL 0.48 top.
- **Actual:** identical (`8 ملفات | 164 LOC | 21 وحدة`; top-5 identical).
- **Limitations:** This scan exercises `extract.py` regex path, **NOT** `adapters/` — proving E4 does not validate the AST path. Paper discloses this (§9/§11.5). Audit confirms disclosure is accurate.
- **Class:** **EXPERIMENTALLY_VERIFIED** (as a claim about the CLI regex path only)

## E5 — Git state

- **Experiment ID:** E5
- **RQ:** Is the tree clean / what is the commit history?
- **Expected (Paper 01):** "Clean tree; 2 commits (`c46c3e9`, `76d5257`)"
- **Actual:** 3 commits (`1cd47e0` "chore: phase-1 pre-work inspection report" added); status shows untracked `blackbox/adapters/`, `docs/adr/`, `research/` (not clean in the tracked-file sense; no tracked diffs).
- **Class:** **PARTIALLY_VERIFIED** (procedure valid; expected output stale — commit `1cd47e0` post-dates the snapshot).

## Audit-only probes (not in Paper 01, for contradiction-triangulation)

- `grep -n adapters blackbox/cli.py` → **no hits** (confirms adapters-bypass claim).
- `grep -n confidence adapters/*.py` → AST `0.95` (base.py:243,250); fallback `0.6` (registry.py:59,85); FileFacts fallback `0.55` (base.py:49). Confirms Accuracy Audit finding.
- `find . -name "requirements*.txt" -o -name "pyproject.toml"` (excl. `.venv`) → **none**. Confirms missing pinning claim.

**General reproducibility note:** E1–E4 are re-runnable with repo + `.venv` as-found. Absent `.venv`, E1/E2 cannot reproduce (by design — no install allowed in this phase). No alternative numbers have been invented here.
