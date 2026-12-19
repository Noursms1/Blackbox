# Research Paper 01 — Multi-Language Code Intelligence

**Title:** Multi-Language Code Intelligence for BLACKBOX: Comparing Tree-sitter, Compiler-AST, LSP, Regex, and Hybrid IR Architectures  
**Date:** 2026-11-06  
**Author role:** Research agent for BLACKBOX (Crouton Alpha)  
**Status:** COMPLETE + AMENDED (Phase 3, 2026-11-06; see field correction below) + pending human review before ADR acceptance  
**Tooling disclosure:** `paper-lantern explore_approaches` was requested but **is not available** in this environment. It was NOT used. All comparative evidence below is from [Official-Docs] and [Project-Experiment] only.

> **C1 Correction Notice (Phase 3, 2026-11-06; original results preserved, only descriptions corrected):**
> The legacy `confidence` numbers (0.95 / 0.55–0.60) are **provenance tiers** (unmeasured labels assigned in `blackbox/adapters/base.py`), **NOT measured accuracy, precision, recall, or any empirical error rate**. No Ground Truth corpus exists; no Precision/Recall/F1 study has been performed. `extraction_method` (how a fact was extracted: `TREE_SITTER`/`REGEX`/`COMPILER_AST`/`LSP`/`HEURISTIC`) and `provenance_tier` (trust category: `TIER_A` tree-sitter-derived, `TIER_B` regex-derived, `TIER_C` heuristic-derived) are **distinct axes**. Wherever this paper still prints 0.95/0.60, read it as "TIER_A (unmeasured)" / "TIER_B (unmeasured)". E5 is corrected (3 commits, not 2) — see §8.2. The engine supports **14 language ids** in `languages.py` with **8 tree-sitter grammar wheels** installed (`tree_sitter_python/javascript/typescript/php/java/c/cpp/c_sharp`); TypeScript is counted as a separate wheel but shares the `js` language id for CLI detection. This notice satisfies audit condition C1; detail in `research/audits/paper-01/audit_report.md` §4.

---

## 1. Abstract

BLACKBOX must analyze a mixed codebase — modern languages (Python, JS/TS, PHP, Java, C/C++, C#) for which mature parsers exist, and legacy languages (COBOL, VB6, Classic ASP, Delphi/Pascal, PowerBuilder, FoxPro, Fortran) for which no official tree-sitter grammar was installed in this environment — inside a single local-first engine runnable on Android Termux with Python 3.12.

This paper compares five candidate architectures — (A) pure Regex extraction, (B) Tree-sitter incremental concrete-syntax parsing, (C) compiler-based AST (per-language native AST), (D) Language Server Protocol (LSP) as analysis engine, (E) Hybrid: Tree-sitter where grammars exist + Regex fallback + a typed Intermediate Representation (IR) — across 12 fixed criteria (Architecture, Technical Feasibility, Performance, Accuracy, Security, Scalability, Maintainability, Integration Complexity, Termux Compatibility, Production Readiness, Development Cost, Limitations).

[Project-Experiment] In the current repository, Tree-sitter 0.26.0 with 8 language bindings (Python, JS, TS, PHP, Java, C, C++, C#) parses and extracts definitions/calls/imports with `extraction_method=TREE_SITTER`, `provenance_tier=TIER_A` (unmeasured provenance label; the legacy field `confidence=0.95` is that tier marker, **not** 95% accuracy). The 7 legacy languages fall back to Regex with `extraction_method=REGEX`, `provenance_tier=TIER_B` (unmeasured; legacy `confidence` 0.55–0.60 is that tier marker, **not** measured precision/recall), explicitly annotated per-fact in `blackbox/adapters/base.py` and `registry.py`. The existing CLI scan of `samples/demo` (8 files, 164 LOC, 21 symbols, 6 legacy languages) succeeds; the test suite passes 6/6.

[Agent-Inference] **Recommendation: Adopt (E) Hybrid IR** — keep the current base+registry design, promote it to an explicit IR contract, keep Regex as labelled fallback (never presented as AST), defer LSP and compiler-AST to later phases gated by new evidence. This judgment is recorded as **ADR-0001** in `docs/adr/0001-hybrid-tree-sitter-regex-ir.md`.

## 2. Research Questions

- **RQ1.** Which architecture maximizes extraction accuracy for the 8 modern languages while honestly degrading for the 7 legacy languages (no official grammar installed)?
- **RQ2.** Which architecture adds a new language with least disruption to `graph`, `score`, `report`, and future `compatibility`/`migration` modules?
- **RQ3.** Which architecture runs within Termux constraints (no root, limited RAM/CPU, Android process reaping, pip wheel availability for `arm64`)?
- **RQ4.** How is per-fact provenance (AST vs heuristic) and confidence preserved end-to-end (adapters → graph → JSON/Markdown reports) so downstream claims never overstate certainty?

## 3. Problem Statement

BLACKBOX's product claim is "understand before you convert, preserve behavior". That claim collapses if the extractor silently mis-identifies procedures, calls, or imports — especially for legacy code where errors are hardest for a reviewer to spot. The engine therefore needs:

1. A **uniform fact model** (`Symbol`, `imports`, `calls`, `globals`, `source`, `confidence`) independent of parser technology.
2. **Honest degradation**: when no AST is available, the system must say so in the report, not pretend equivalence.
3. **Extensibility**: adding PowerBuilder or a new C-family language should be a data/configuration change, not a rewrite of graph/scoring.
4. **Local-first safety**: static analysis only; never execute scanned code automatically (see Paper 07).

The pre-Phase-1 MVP used Regex tables in `blackbox/languages.py` for all languages. That was expedient but over-claimed: Regex cannot reliably scope nested definitions, distinguish calls inside strings/comments, or compute cyclomatic complexity from branch nodes. Phase 1 introduced `blackbox/adapters/` (AST when available, Regex fallback) with per-fact `source`/`confidence` — but the architectural choice had not been researched or recorded.

## 4. Background

### 4.1 Tree-sitter [Official-Docs]
Tree-sitter is an incremental parsing library that builds a concrete syntax tree and updates it efficiently on edits. Its stated goals: general enough for any language, fast enough for per-keystroke editing, robust to syntax errors, dependency-free C11 runtime embeddable anywhere. [Official-Docs → treesitter-docs, tree-sitter.github.io/tree-sitter/]

The docs list upstream grammars for C, C++, C#, Java, JavaScript, PHP, Python, TypeScript and others. The Python binding (`tree-sitter` 0.26.0, `LANGUAGE_VERSION=15`) exposes `Language`, `Parser`, `Tree`, `Node`, `Query`/`QueryCursor`. [Official-Docs → treesitter-parsers, tree-sitter.github.io/tree-sitter/using-parsers/; tree-sitter.github.io/py-tree-sitter/]

Critical ABI note from the docs: a language generated by a newer CLI than the runtime is **not** forwards-compatible. Pinning runtime+grammar versions matters (see §9).

### 4.2 Language Server Protocol [Official-Docs]
LSP standardizes editor↔language-server communication (JSON-RPC) for features like completions, go-to-definition, references. LSIF stores the same information as a graph for web UI without local source. Microsoft's site describes LSP as reusing one server across editors. [Official-Docs → lsp-docs, microsoft.github.io/language-server-protocol/ — spec v3.18 cited]

LSP is **workspace- and server-oriented**, not a batch file-parser library. Using it as an analysis engine means launching per-language servers, managing initialization/capabilities, and depending on server quality per language.

### 4.3 Compiler-based AST [Official-Docs]
Each language exposes its own AST to varying degrees. Example: Python's `ast` module (`ast.parse`) gives a full typed tree; Java/C/C++ require invoking a compiler toolchain (javac, gcc/clang, Roslyn) or dedicated libraries. [Official-Docs → python312-ast-docs]

This yields the most semantic accuracy (types, binding, desugared forms) but multiplies toolchain surface: one toolchain per language, version pinning per toolchain, and — for legacy languages — toolchains that may not exist on Termux at all.

### 4.4 Regex extraction [Project-Experiment baseline]
The MVP's `languages.py` uses per-language `defs`/`calls`/`imports` regexes plus extension + content-fingerprint detection. It is portable and dependency-free, but structural questions (is this call inside function X's body? is this `if` a branch?) are answered by line-range heuristics ("next definition = boundary"), not by a tree.

### 4.5 Intermediate Representation (IR)
An IR is a project-defined, language-agnostic fact schema (units, definitions, references, imports, confidence, provenance) that decouples parsers from consumers. BLACKBOX's `Symbol`/`FileFacts` dataclasses are already an embryonic IR — the decision in this paper is whether to **formalize** that IR as the contract all adapters must emit.

## 5. Related Work & Literature Review

**Honest scope note:** No peer-reviewed evaluation of "BLACKBOX architectures" exists. The literature below is tool documentation and general parsing theory referenced by the tools themselves. I do not cite papers I did not verify, and I do not invent diagnoses.

- [Official-Docs] Tree-sitter's "Underlying Research" page names five sources (incremental parsing in software development environments; context-aware scanning for extensible languages; efficient flexible incremental parsing; incremental analysis of real languages; error recovery for LR parsers). I have recorded this lead in `references.bib` **without** fabricating author/DOI metadata, because I did not retrieve those PDFs. They are background context, not quantitative evidence for BLACKBOX.
- [Official-Docs] LSP specification (v3.18) defines messages for navigation; it does not define batch-analysis semantics comparable to AST extraction.
- [Project-Experiment] No external benchmark was run for this paper beyond the in-repo fixtures. Any performance number in §8 is labelled accordingly.

**Gap:** There is no published head-to-head of Tree-sitter vs compiler-AST vs LSP for *legacy, grammar-poor* languages under Termux constraints. BLACKBOX must decide on docs + local experiments, and say so.

## 6. Methodology

1. **INSPECT** [Project-Experiment]: Read `README.md`, `INSPECTION_REPORT.md`, `blackbox/languages.py`, `blackbox/adapters/base.py`, `blackbox/adapters/registry.py`, `blackbox/cli.py`, `blackbox/graph.py`; ran `python -m unittest tests.test_blackbox` (6/6 OK) and `python -m blackbox scan samples/demo` (8 files, 164 LOC, 21 symbols).
2. **ENVIRONMENT CHECK** [Project-Experiment]: `pip list` in `.venv` — `tree-sitter 0.26.0`, `tree-sitter-{python,javascript,typescript,php,java,c,cpp,c-sharp}`, `fastapi 0.162.0`, `uvicorn 0.54.0`, `pydantic 2.14.3`. `ts_available()` returns True for 8 languages, False for 7 legacy.
3. **SOURCE VERIFICATION** [Official-Docs]: Fetched `tree-sitter.github.io/tree-sitter/`, `/using-parsers/`, `/py-tree-sitter/`, and `microsoft.github.io/language-server-protocol/` on 2026-11-06. Recorded URLs + access date in `references.bib`. One fetch (old LSP spec path) returned 404 — recorded, not hidden.
4. **COMPARISON** [Agent-Inference]: Scored each alternative on the 12 mandated criteria using docs + local experiments. Scores are qualitative (High/Med/Low) — no invented numeric benchmarks.
5. **DECISION**: Wrote ADR-0001; **no engine code was changed** in this iteration (per directive §9.8). Only `research/` + `docs/adr/` files added.

## 7. Architecture Comparison

### 7.1 Alternatives
- **A. Pure Regex** (MVP status quo, `languages.py`)
- **B. Tree-sitter only** (no fallback; legacy languages marked unparsed)
- **C. Compiler-AST per language** (Python `ast`, Java via javac, etc.)
- **D. LSP as engine** (launch language servers, query workspace)
- **E. Hybrid TS + Regex fallback + IR** (current `adapters/` design, formalized) ← **recommended**

### 7.2 Comparison table (12 criteria)

| Criterion | A. Regex | B. TS only | C. Compiler-AST | D. LSP | E. Hybrid IR ★ |
|---|---|---|---|---|---|
| 1. Architecture | Single regex table | Grammar-per-lang, no fallback | Toolchain-per-lang | Server-per-lang + JSON-RPC | Adapters → IR → consumers |
| 2. Technical Feasibility | Trivial, already built | Easy for 8 langs; impossible for 7 legacy | Hard: 15 toolchains, some uninstallable on Termux | Medium: needs server binaries per lang | Good: TS where avail., Regex elsewhere |
| 3. Performance | Fast (linear regex) but O(n²) call-site scans in `registry.py` | Fast, incremental (docs: keystroke-scale) | Slow (process spawn per file) | Slow (server boot + round-trips) | Moderate: TS fast; Regex path bounded by `_MAX_FILE` |
| 4. Accuracy (TIER, unmeasured) | TIER_B (regex heuristic, unmeasured) — range heuristic, no nesting | TIER_A (tree-sitter-derived, unmeasured) for 8 langs; **absent** for legacy | Highest where toolchain exists (unmeasured here) | High for navigation; not batch-complete | TIER_A (8) + labelled TIER_B (7) — all unmeasured |
| 5. Security | Static only, safe | Static only, safe | Risk: toolchain may need to process untrusted source; mostly static | Server processes + file watcher surface | Static only, safe; never executes client code |
| 6. Scalability | File-count linear, accuracy degrades with size | Good: per-file trees, DAG-able | Poor on Termux (process-per-file) | Poor: long-lived servers, memory | Good: per-file adapters, parallelizable |
| 7. Maintainability | One table, but N regexes drift per lang | Grammar updates need ABI pin | Worst: version matrix per toolchain | Server upgrades break clients | Best: add lang = +1 adapter + IR-typed output |
| 8. Integration Complexity | None | Low (Python binding) | High | High (capabilities, workspace) | Low-Med (already integrated) |
| 9. Termux Compatibility | Perfect (stdlib `re`) | Good: prebuilt wheels exist for 8 langs on `arm64` (verified in `.venv`) | Poor: javac/clang/rosetta not guaranteed; 100 MB+ installs | Poor: servers are JARs/binaries, heavy | Good: same as B for modern; stdlib for legacy |
| 10. Production Readiness | Claimed too much (no provenance) | Readiness split: prod for 8, absent for 7 | Readiness per-lang uneven | Readiness high for editors, unproven for batch audit | Prod-ready with caveats: provenance in every report |
| 11. Development Cost | Lowest now, highest later (false confidence) | Med (grammar mapping per lang) | Highest | High | Med (formalize IR; rest aligns with Phase-1 plan) |
| 12. Limitations | Cannot scope/calls/complexity reliably | Legacy languages: **concedes 7 of 15** | No legacy modernization value (no COBOL toolchain) | Not designed for offline batch; LSIF ≠ analysis | Two-tier quality (0.95 vs 0.60) must stay visible; ABI pin risk |

### 7.3 Legacy languages without official grammars [Project-Experiment + Official-Docs]
In this environment `.venv` contains **no** `tree-sitter-cobol`, `tree-sitter-vb6`, `tree-sitter-delphi`, `tree-sitter-foxpro`, or `tree-sitter-fortran` packages evaluated. `ts_available()` correctly returns False for all 7 legacy languages. Therefore:

- Option B (TS-only) would mark **all 7 target legacy languages unparsed** — i.e., the product's primary market (Egypt/Gulf legacy estates) would have empty reports. **Rejected on product grounds**, not on technical grounds.
- Community grammars exist in the wider ecosystem (per Tree-sitter's community-binding list philosophy), but I did not install or evaluate them here; I do not claim they are production-quality. The honest posture: **Regex fallback labelled `heuristic`, confidence 0.55–0.60, with a named upgrade path to a vetted grammar later.** Adopting an unvetted grammar silently would be worse than the labelled fallback.
- Delphi binding appears in Tree-sitter's third-party list (Delphi binding), but that is a binding for consuming Tree-sitter *from* Delphi, not a Delphi grammar — I do not conflate them.

### 7.4 Termux-specific analysis [Agent-Inference grounded in Project-Experiment]
- Termux + Python 3.12 + `arm64` Android: pip wheels for the 8 modern grammars installed cleanly into `.venv` (verified). No native compilation was required.
- Compiler-AST (C) would require `clang`/SDK; (D) would require JVM servers; both violate the "local, low-spec phone" deployment story from `INSPECTION_REPORT.md`.
- Regex path uses only stdlib (`re`, `os.walk`) and `_MAX_FILE = 2_000_000` bound — safe under Android memory pressure; Tree-sitter path parses per-file bytes and is incremental-friendly.
- ABI risk: docs warn newer-CLI grammars are not forwards-compatible with older runtimes. Pin `tree-sitter==0.26.0` + grammar wheels in `requirements` (planned; see §10).

## 8. Evaluation Criteria & Experimental Evidence

### 8.1 Criteria
Extraction must be scored on: (i) symbol recall/precision per language, (ii) call/import correctness, (iii) complexity derivation fidelity, (iv) provenance visibility, (v) runtime on Termux-class hardware, (vi) failure mode (graceful fallback vs crash).

### 8.2 Experiments run [Project-Experiment]

| # | Command | Result |
|---|---------|--------|
| E1 | `.venv/bin/pip list` | `tree-sitter 0.26.0`, 8 grammars, `fastapi 0.162.0`, `uvicorn 0.54.0`, `pydantic 2.14.3` |
| E2 | `ts_available()` probe | True: `python,javascript,typescript,php,java,c,cpp,csharp`; False: 7 legacy |
| E3 | `.venv/bin/python -m unittest tests.test_blackbox` | 6/6 OK |
| E4 | `.venv/bin/python -m blackbox scan samples/demo -o /tmp/bb-out` | 8 files, 164 LOC, 21 symbols, 6 legacy languages; top priority COBOL 0.48 → Java/C# |
| E5 | `git status` / `git log` | 3 commits (`c46c3e9`, `76d5257`, `1cd47e0`); untracked: `blackbox/adapters/`, `docs/adr/`, `research/`; no tracked diffs at paper time; no engine files changed by this paper |

**Not run** (explicitly): no benchmark of parse time, no LSP server, no compiler toolchain, no community-grammar evaluation. I do not claim numbers for them.

## 9. Results

- Tree-sitter path works for 8 grammar wheels / 14 language ids with real AST symbols, calls, complexity (branch-node count + 1), and imports — `provenance_tier=TIER_A` (unmeasured; legacy field was `confidence=0.95`), `extraction_method=TREE_SITTER`.
- Regex fallback works for 7/14 legacy language ids with range-heuristic scoping — `provenance_tier=TIER_B` (unmeasured; legacy field was `confidence` 0.55–0.60), `extraction_method=REGEX`, **always annotated** in `FileFacts.notes` ("No tree-sitter grammar installed… → regex fallback").
- Existing CLI path (`cli.py` → `extract.py` → `graph.py`) still uses Regex tables and does **not yet consume** `adapters/collect_facts`. This is a known integration debt, not a hidden gap: see §10 plan item P1.
- No alternative dominates Hybrid on all 12 criteria; Hybrid is the only one that is simultaneously accurate *and* honest *and* Termux-viable *and* extensible.

## 10. Discussion

**Why not TS-only?** It would be cleaner code and higher average confidence, but it abandons the legacy market entirely. BLACKBOX's commercial premise (Egypt/Gulf legacy estates, COBOL/VB6/Delphi/FoxPro) makes that a non-starter. Honest low-confidence beats silent emptiness.

**Why not compiler-AST everywhere?** It is the accuracy ceiling, and for Python in isolation `ast` is excellent. But BLACKBOX needs 15 languages, not 1. The version/toolchain matrix on Termux (where `javac`, `clang`, or a COBOL compiler cannot be assumed) makes this undeployable as the *default*. It remains a valuable *targeted* upgrade for specific languages later (e.g., Python `ast` for precise `behavioral` work in Paper 05).

**Why not LSP?** LSP servers are designed for interactive editors: capabilities negotiation, workspaces, diagnostics, hover. BLACKBOX needs deterministic batch extraction over ZIP uploads with no server processes. LSP adds a failure domain (server crash ≠ parse error) and would need one server per language before BLACKBOX extracts a single fact. Deferred, not rejected forever.

**Hybrid IR risk:** Two-tier confidence can be misread if UI/report design lets `heuristic` rows blend with `ast` rows. Mitigation is process, not code: every report row carries `source`+`confidence`; graph edges (Paper 03) must carry them too; the Web UI must visually separate them (planned).

## 11. Limitations

1. **No community-grammar evaluation.** Legacy accuracy is capped at Regex heuristic until a vetted grammar is adopted; estimates of "0.60" are engineering labels, not measured precision/recall.
2. **No performance benchmark.** §7.3 performance cells are qualitative (docs claims + linear-vs-process-spawn reasoning), not timings.
3. **ABI fragility.** `Language` ABI vs grammar CLI version mismatch will break parsing; pinning is planned but not yet in `requirements`.
4. **Graph still heuristic.** `graph.py` name-matching (`by_base`, first-match symbol) is fragile for polyglot repos — full treatment in Paper 03.
5. **CLI/adapters drift.** `cli.py` currently bypasses `adapters.collect_facts`; until integration (P1), two extraction codepaths exist.
6. **Research tool gap.** Paper-Lantern was unavailable; the comparison is doc+experiment based, not a systematic literature search.

## 12. Security Considerations

- All five alternatives are **static** in principle; none needs to execute scanned code. The Hybrid keeps that invariant: Tree-sitter parses bytes only; Regex reads text only.
- Compiler-AST and LSP variants enlarge the attack surface (subprocesses, network sockets, stdio JSON-RPC). Avoiding them as the default *reduces* risk — a security argument for Hybrid beyond accuracy.
- Archive/ZIP handling (Zip Slip, Path Traversal, size limits) is **out of scope for this paper** and deferred to Paper 07. No ZIP ingestion is claimed here.

## 13. Recommendations

1. **Adopt Hybrid TS + Regex + formal IR (ADR-0001).** Keep `adapters/base.py` + `registry.py` shape; add a versioned IR dataclass/schema (`ir.py`) as the single contract.
2. **Integrate adapters into `cli.py`** (plan P1) so provenance flows to `report*.md`/JSON; delete the divergent direct-`extract` path only after tests pass.
3. **Pin versions:** `tree-sitter==0.26.0` + 8 grammar wheels in a committed requirements file; test ABI import at startup with a clear error message.
4. **Never merge provenance tiers in UI:** render `TIER_A (TREE_SITTER, unmeasured)` and `TIER_B (REGEX, unmeasured)` with distinct styling and a legend; always show `extraction_method` + `provenance_tier` together (they are distinct axes).
5. **Grammar onboarding rubric** for any future legacy grammar: provenance (upstream/community), maintenance activity, ABI compatibility, test fixture corpus, fallback behavior. No silent adoption.

## 14. References

See `research/references.bib` for full BibTeX. Key sources accessed 2026-11-06:

- [Official-Docs] Tree-sitter docs: https://tree-sitter.github.io/tree-sitter/
- [Official-Docs] Tree-sitter using-parsers: https://tree-sitter.github.io/tree-sitter/using-parsers/
- [Official-Docs] py-tree-sitter 0.26.0: https://tree-sitter.github.io/py-tree-sitter/
- [Official-Docs] LSP/LSIF: https://microsoft.github.io/language-server-protocol/ (spec v3.18 referenced)
- [Official-Docs] Python `ast`: https://docs.python.org/3/library/ast.html
- [Project-Experiment] Repo commands E1–E5 in §8.2 (re-runnable).

Reliability: official docs are primary sources for what the tools *claim*; they are not independent evaluations. No DOI is asserted for any entry.

## 15. Engineering Decision Linkage (mandatory close-out)

### 15.1 Proposed decision
**Adopt (E) Hybrid IR**: Tree-sitter AST where grammar+wheel available (8 grammar wheels / 14 language ids), labelled Regex fallback for 7 legacy language ids, unified under an explicit IR with per-fact `extraction_method` + `provenance_tier` (unmeasured provenance labels — **not** accuracy measurements; no Ground Truth exists).

### 15.2 Rejected alternatives (with reasons)
| Alternative | Reason for rejection/deferral |
|---|---|
| A. Pure Regex | Cannot scope/calls/complexity reliably; over-claims; no provenance |
| B. TS-only | Abandons 7/7 legacy target languages; product-invalid |
| C. Compiler-AST (now) | Toolchain matrix undeployable on Termux; revisit per-language (e.g., Python `ast` in Paper 05) |
| D. LSP (now) | Editor-oriented, server-process heavy; revisit if LSIF graph export becomes a product need |
| Full IR with cross-language semantic analysis (type-level) | Premature: symbol/call-level IR suffices until Papers 02–03 demand more |

### 15.3 Affected modules
`blackbox/adapters/` (formalize → `ir.py`), `blackbox/cli.py` (P1 integration), `blackbox/graph.py` (consume IR, Paper 03), `blackbox/report*.py` (surface provenance), `requirements` (pin) — **none modified in this iteration**.

### 15.4 Minimal changes required (plan, NOT executed)
- **P0 (research):** This paper + ADR-0001 reviewed.
- **P1 (implement):** `cli.py` calls `adapters.collect_facts`; reports carry `extraction_method` + `provenance_tier` columns (unmeasured provenance labels, not accuracy).
- **P2 (harden):** pin requirements; startup ABI check; fixture corpus per language (Paper-01 exit criteria).
- **P3 (extend):** grammar onboarding rubric applied to COBOL/Delphi candidates if vetted grammars appear.

### 15.5 Tests that prove the choice
- Existing: `python -m unittest tests.test_blackbox` (6/6) must stay green after P1.
- New (planned, not yet written): per-language fixture test asserting `source`/`confidence` per language; fallback test asserting legacy notes present; ABI-mismatch test asserting explicit error, not silent mis-parse.

### 15.6 Residual risks
- Regex tier remains the weak tier; any legacy claim in UI must carry its `provenance_tier` + `extraction_method` (unmeasured provenance, not accuracy).
- ABI drift between wheels and runtime.
- Two extraction codepaths until P1 lands (drift risk).

### 15.7 Decision status
**PROPOSED (pending human review)** — becomes `Accepted` by flipping ADR-0001 status after review. Per directive §5, **no engine change is executed before this review.**

---

## Appendix A — Current architecture snapshot [Project-Experiment, 2026-11-06]

```text
detector (languages.py: extension + fingerprint)
   → metrics (LOC/complexity: regex branch-kw counts)
   → extract (legacy regex)          [cli still uses this path]
   → adapters (base.py + registry.py) [AST 8 / Regex 7, provenance-tagged — NOT yet wired to cli]
   → graph (name-match file/sym edges)
   → score → report (MD/JSON/DOT)
```

## Appendix B — What was NOT done here
- No source file modified. No test modified. No grammar installed.
- No per-language precision/recall measurement. No benchmark. No LSP/compiler trial.
- No claim that legacy languages are "AST-supported". They are Regex-fallback, labelled as such.
