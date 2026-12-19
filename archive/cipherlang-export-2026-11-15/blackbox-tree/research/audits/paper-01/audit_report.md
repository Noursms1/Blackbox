# Audit Report — Paper 01 (Phase 2, Independent Audit)

**Auditor role:** Independent architecture / PL / security / QA team (Crouton Alpha)  
**Date:** 2026-11-06  
**Scope:** `research/01_multi_language_intelligence.md` + `docs/adr/0001-hybrid-tree-sitter-regex-ir.md` against current code  
**Constraints honoured:** No engine file modified, no package installed, no `cli.py` wiring, no untrusted code executed, no results fabricated, no auto-accept of ADR-0001. Audit only.

## 1. What was inspected (INSPECT)
File existence checked live (shell `ls` + `find`, excl. `.venv/.git/out`):

| Claimed path | Status |
|--------------|--------|
| `research/01_multi_language_intelligence.md` | EXISTS |
| `research/README.md` | EXISTS |
| `research/references.bib` | EXISTS |
| `research/RESEARCH_ROADMAP.md` | EXISTS |
| `research/architecture_decisions.md` | EXISTS |
| `docs/adr/0001-hybrid-tree-sitter-regex-ir.md` | EXISTS |
| `docs/adr/0000-template.md` | EXISTS |
| `blackbox/adapters/base.py` | EXISTS (262 lines, read fully) |
| `blackbox/adapters/registry.py` | EXISTS (107 lines, read fully) |
| `blackbox/cli.py` | EXISTS (119 lines) |
| `blackbox/graph.py` | EXISTS (58 lines) |
| `requirements.txt` | **MISSING** — no `requirements*.txt` or `pyproject.toml` in repo root or max-depth-2 |

Other facts:
- `git status`: `?? blackbox/adapters/`, `?? docs/adr/`, `?? research/` — all untracked. Git log is 3 commits (`c46c3e9`, `76d5257`, `1cd47e0`); Paper 01 + ADR + adapters were never committed.
- `cli.py` does NOT import `adapters` (grep: zero hits). It still calls `extract.extract()` (legacy regex) directly.
- Pinning (`tree-sitter==0.26.0` + grammar wheels) claimed as "planned" in Paper 01 §7.4/§13 — correctly not present (no requirements file).

## 2. Verdict summary
| Audit area | Verdict |
|------------|---------|
| References (.bib) | **PARTIALLY_VERIFIED** → details: `references_verification.md` |
| Accuracy numbers (0.95 / 0.55–0.60) | **ENGINEERING_ASSUMPTION mislabelled** → `audit_report.md` §4; must not be read as measured accuracy |
| Experiments E1–E5 | E1,E2,E3,E4 **EXPERIMENTALLY_VERIFIED** (re-run live); E5 **PARTIALLY_VERIFIED** (commit count stale — now 3 commits, not 2) |
| Architecture choice (Hybrid IR) | Directionally sound; re-scored 12 criteria in `architecture_scorecard.md` — no numeric scores, qualitative only |
| IR contract | Current `Symbol`/`FileFacts` is an **embryonic** IR, not a contract → proposal in `ir_contract_proposal.md` |
| Security | Static-only invariant holds today; recursion/symlink/size limits need enforcement → `security_review.md` |
| Test strategy | 6/6 green but coverage is smoke-only; full strategy in `test_strategy.md` |
| ADR-0001 | **Not accepted** by this audit. Recommendation: **B. APPROVE WITH CONDITIONS** (see §7) |

## 3. Contradictions found
1. **E5 staleness:** Paper 01 §8.2 says "2 commits"; live log shows 3 (`1cd47e0` added). Minor but proves the paper's snapshot is stale.
2. **"Prod-ready with caveats: provenance in every report" (§7.2):** Today `cli.py` bypasses adapters, so scan reports contain NO `source`/`confidence`. The caveat is design-intended, not currently true at runtime. Paper discloses this in §9/§11.5 but §7.2 wording overstates readiness.
3. **Accuracy table §7.2 row 4** presents 0.95/0.60 alongside "High/Low" qualitative cells — reader may interpret digits as measured accuracy. Paper §11.1 corrects this, but the table itself invites misreading. Must relabel (condition C1 below).
4. **`AST_LANGS` LHS vs legacy list:** Paper says 8 modern + 7 legacy = 15. Code lists 14 in `languages.py` (no standalone `js`? actually `js` covers JS/TS — count is 14 specs: 7 legacy + 7 modern where `js` is one entry). The "8 grammars" count includes TS as separate wheel. Wording is consistent enough but should be disambiguated in revision (14 language ids, 8 TS wheels).
5. **Delphi binding confusion risk:** Paper correctly notes Delphi binding ≠ grammar; audit confirms page lists `modersohn/delphi-tree-sitter` under third-party bindings. No error, but worth keeping explicit.

## 4. ACCURACY AUDIT (explicit)
Paper's digits:

- `base.py:243,250` — `confidence=0.95` hardcoded for every AST symbol/import.
- `base.py:24` default `0.6`; `registry.py:59,85` — `confidence=0.6`; `FileFacts.confidence` returns `0.55` when unparsed/empty.
- **No measurement behind these numbers.**

| Question | Answer |
|----------|--------|
| Measured? | **No.** Constants in source, not statistics. |
| Ground truth? | **Absent.** No labelled corpus, no human-adjudicated symbol list. |
| Precision / Recall / F1? | **None computed.** §8.2 experiments assert existence/counts, not correctness vs truth. |
| Same-file comparison across architectures? | **None.** Regex vs TS were never scored on identical fixtures against truth. |
| Verdict | Digits are **ENGINEERING_ASSUMPTION** used as provenance tier markers. Paper §11.1 admits this ("engineering labels, not measured precision/recall"), but §1, §7.2, §9, ADR Decision point 1, and `architecture_decisions.md` repeat digits without that qualifier. |

**Required correction (condition C1):** Rename semantics to `provenance_tier` (e.g., `ast=1.0 tier`, `heuristic=lower tier`) or prefix `target_confidence` until a fixture-based Precision/Recall study replaces labels with measurements. Until then, ANY external statement must say "labelled tier, not measured accuracy".

## 5. What is true / false / unproven
- **PROVEN (re-run live 2026-11-06):** 8 TS languages available; 7 legacy fallback; 6/6 tests pass; demo scan 8 files/164 LOC/21 symbols; adapters not wired to cli; no requirements file; 3 commits (not 2).
- **FALSE if read literally:** "provenance in every report" (cli bypasses adapters); E5 commit count; any reading of 0.95 as 95% accuracy.
- **UNPROVEN:** parse-time/performance claims ("keystroke-scale" is docs, not Termux timing); Termux `arm64` wheel claim for all 8 (verified present in `.venv` here — but `.venv` may be x86-based Ubuntu in this container; host reports `Python 3.12.3 /usr/bin/python3` — arch not asserted); legacy regex recall; LSP/compiler alternatives (never trialled).

## 6. Architecture failure modes (Hybrid IR)
See `architecture_scorecard.md` for full 12-criteria table. Top failure modes requiring conditions:
1. **Two-tier blindness:** if UI/reports blend tiers, downstream decisions inherit heuristic error silently.
2. **ABI drift:** grammar CLI vs runtime mismatch fails **silently or loudly?** — `base.py` catches Exception at import and sets `TS=False` (fail-open to Regex). Acceptable but must warn loudly, not silently.
3. **Regex O(n²) call-site scans** (`registry.py` `_external_per_symbol` re-scans text per symbol; `_walk` recursion without depth guard on deeply nested files).
4. **Graph fragility:** name-match first-hit (`graph.py:8-35`) — polyglot collisions, duplicate basenames.

## 7. FINAL DECISION GATE
**B. APPROVE WITH CONDITIONS** — the Hybrid direction is defensible on docs + local evidence; unconditional approval is not, because accuracy digits are unmeasured, requirements pinning is absent, provenance does not y
et reach reports (cli bypass), and the IR contract is not yet formalized.

Conditions (all verifiable before P1 wiring or immediately at P1):
- **C1 (paper/ADR text):** Relabel 0.95/0.55–0.60 as *provenance tiers (unmeasured)* everywhere; add sentence "No Precision/Recall study has been performed."
- **C2 (requirements):** Commit `requirements.txt` (or pyproject lock) pinning `tree-sitter==0.26.0` + 8 grammar versions + `fastapi/uvicorn/pydantic` used in Phase 1; document install for Termux.
- **C3 (provenance integrity):** At P1, every report row/edge must carry `source`+`confidence` (or tier) and the two tiers must be visually/lexically distinct; no silent blending.
- **C4 (IR formalization):** Land `ir.py` per `ir_contract_proposal.md` (design frozen before implementation) with four `ExtractionMethod` values: `AST_DERIVED`, `TREESITTER_DERIVED`, `REGEX_DERIVED`, `HEURISTIC_DERIVED`.
- **C5 (tests):** Add per-language fixture tests asserting `source`/`confidence` per language + fallback-note assertion + malformed-input non-crash test (see `test_strategy.md`), all green before cli wiring merges.
- **C6 (ABI loudness):** Startup must log a WARNING when `TS=False` (fallback mode) — not silently degrade.

If C1–C6 are met, ADR-0001 may flip Proposed → Accepted by a human reviewer note. If any fails, decision drops to C. REVISE.

Rejection (D) is not warranted: no evidence contradicts the Hybrid direction; evidence is incomplete, not adverse.

## 8. Proposed paper revisions (no replacement of original)
- Fix E5 commit count; disambiguate 14 ids vs 8 wheels; reword §7.2 readiness cell; add Accuracy Audit box referencing this audit; append "Audit 2026-11-06: APPROVE WITH CONDITIONS" pointer to audit folder (original untouched per rule 8).

## 9. Deliverables & engine-integrity confirmation
Files created (ONLY in `research/audits/paper-01/`): 8 files listed in §10 of final chat report.  
**Engine files changed: NONE.** Verified by `git status` showing only untracked `blackbox/adapters/`, `docs/adr/`, `research/` (pre-existing untracked from Phase 1/paper work) and no tracked-file diffs. This audit added only `research/audits/…`.
