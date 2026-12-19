# Architecture Scorecard — A–E Re-evaluation (Paper 01)

**Method:** Qualitative rubric only (Strong / Adequate / Weak / Inadequate). **No numeric scores** — any single-number average would hide the trade-offs the decision turns on. Scores are ENGINEERING_ASSUMPTION grounded in docs + re-run experiments, except where marked EXPERIMENTALLY_VERIFIED.

## 12 criteria (audit set — Language Coverage replaces Paper-01 "Architecture" granularity; both kept)

| # | Criterion | A Regex | B TS-only | C Compiler-AST | D LSP | E Hybrid IR |
|---|-----------|---------|-----------|----------------|-------|-------------|
| 1 | Language Coverage | Strong (15 regex tables) | Inadequate (8/15; 7 legacy empty) | Weak (≤8 with toolchains; legacy ~0) | Inadequate (servers ≠ coverage; 15 servers needed) | Strong (15: 8 AST + 7 fallback) |
| 2 | Parsing Accuracy | Weak (no CST; range heuristic) | Strong (8), absent (7) | Strong where available | Strong for nav; not batch | Strong (8) + Weak-but-labelled (7) |
| 3 | Symbol Extraction | Weak (nested unscoped; duplicate-prone) | Strong | Strong | Strong (definition queries) | Strong/Weak split — EXPERIMENTALLY_VERIFIED split exists |
| 4 | Scope Resolution | Inadequate (next-def boundary) | Strong (tree ranges) | Strong (binding) | Strong (server) | Strong (AST tier); Weak (fallback tier) |
| 5 | Dependency Analysis | Weak (first-hit name match in graph.py) | Adequate (accurate calls; still needs resolver) | Adequate | Adequate (LSIF graph) | Adequate (graph needs Paper-03 work regardless of parser) |
| 6 | Error Recovery | Weak (regex matches anyway, silently) | Strong (docs: robust to syntax errors; E-MARKED VERIFIED) | Adequate (toolchain errors) | Adequate | Strong on AST tier; Weak on fallback (must not mask errors) |
| 7 | Performance | Adequate (linear, but `registry.py` O(n²) scans) | Strong (incremental per docs) | Weak (spawn per file) | Weak (boot + RPC per file) | Adequate (AST fast; fallback bounded by `_MAX_FILE`) |
| 8 | Security | Strong (static, stdlib only) | Strong (static, C lib) | Adequate (subprocesses over untrusted input) | Weak (long-lived servers, stdio, watchers) | Strong (static, minimal surface) |
| 9 | Termux Compatibility | Strong (stdlib `re`) | Strong (wheels in `.venv` — EXPERIMENTALLY_VERIFIED here) | Weak (clang/javac/JVM on ARM Termux) | Weak (heavyweight server binaries) | Strong |
| 10 | Extensibility | Adequate (new regex entry) | Adequate (new grammar wheel; ABI pin) | Inadequate (new toolchain) | Inadequate (new server + capabilities) | Strong (new adapter emitting IR; IR isolates graph/score/report) |
| 11 | Maintainability | Weak (regex drift ×15, no shared AST helpers) | Adequate (ABI pins; node-type maps per lang) | Inadequate (version matrix) | Weak (server upgrades ≠ client) | Strong (single IR; per-adapter isolation; fail-open fallback) |
| 12 | Operational Cost | Low runtime; high review cost (untrusted output) | Moderate (pin + wheels) | High (toolchain RAM/disk) | High (servers + supervision) | Moderate (pin + wheels; review cheaper due to provenance) |

## Hybrid IR failure-mode analysis (what could go wrong)

1. **Silent tier-blending** (highest risk): reports/UI that print "symbols=21" without tier breakdown let heuristic error masquerade as AST fact. Mitigated by C3 (per-row provenance + distinct rendering). Severity: High. Detectability (today): Low — because cli bypasses adapters entirely.
2. **Fail-open ABI break:** `base.py:146-148` sets `TS=False` on ANY import exception, then every language silently falls to Regex. Safe (no crash) but must be **loud** (C6: WARNING log + report note). If not loud, a broken wheel looks like "all legacy" overnight.
3. **Recursion / cost blowup:** `_walk` is unbounded Python recursion over tree depth; `_regex_facts` re-scans per symbol. Deeply nested or minified files could blow Termux memory/CPU. Needs depth guard + per-file budget (see Security Review).
4. **Regex false positives from strings/comments:** `_regex_facts` scans raw text without comment/string stripping (compare `metrics.count_lines` which *does* classify). A `"PERFORM X"` in a comment still counts. Acceptable at 0.60 tier **only if labelled** — reinforces C1.
5. **Graph first-hit collision:** `graph.py` resolves a call to the first file with a same-named symbol. Two files defining `Main` (see `asp/portal/login.asp` vs FoxPro `Main` pattern) can misroute. Paper 03 must scope resolution; Paper 01 cannot absorb this risk alone.
6. **Import-target truncation:** AST imports truncate to 140 chars (`import_text` lambda) and JS `require` filtering is prefix-based; long paths may collide. Low severity, correctable in IR formalization.

## Verdict on re-evaluation
Ranking is unchanged (E > B > C > D > A on this product's terms), but the ranking is **conditional**: E wins *because* it makes failure visible. If tier-visibility (C3) or ABI-loudness (C6) is dropped in implementation, E degrades below B (cleaner failure) — that is the real risk to gate on.
