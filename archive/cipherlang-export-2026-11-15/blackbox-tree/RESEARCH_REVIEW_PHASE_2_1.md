# RESEARCH REVIEW — PHASE 2.1 (2026-11-07)

**Question:** Should Parser Integration (TSX + error surfacing) remain embedded in the frozen IR or be deferred until Graph?
**Tooling disclosure:** `paper-lantern explore_approaches` **NOT available** in this environment (no binary in PATH, no /opt/*lantern*). All sources below are official docs + project experiments, retrieved 2026-11-07. No DOI is invented.
**Environment identity (Rule 5):** A. Dev = Android kernel aarch64 container, Python 3.12.3, `/root/projects/Blackbox`, Git `master` (`ref: refs/heads/master`). B. Termux = NOT detected (no `/data/data/com.termux`). C. CI/test = this container.

## Sources (verified)

| # | Title | Publisher | Date | URL | Relevance |
|---|-------|-----------|------|-----|-----------|
| S1 | Tree-sitter (Introduction) | Tree-sitter Project | 2026-11-07 | https://tree-sitter.github.io/tree-sitter/ | incremental + robust + C11 |
| S2 | Using Parsers | Tree-sitter Project | 2026-11-07 | https://tree-sitter.github.io/tree-sitter/using-parsers/ | parser API shape |
| S3 | py-tree-sitter 0.26.0 (`__version__=‘0.26.0’`, `LANGUAGE_VERSION=15/MIN=13`) | Tree-sitter Project | 2026-11-07 | https://tree-sitter.github.io/py-tree-sitter/ | ABI compat + API |
| S4 | 5 underlying research papers (incremental, scanning, parsing, analysis, error recovery) | Berkeley/UMN (listed) | cited in docs | (leads only; NOT retrieved — no bibliographic detail claimed) | research lineage |

## Findings
1. **Error recovery:** "Robust enough to provide useful results even in the presence of syntax errors" (S1) — explains Java's `ERROR`-free tolerant result above; C++/TS surface `ERROR` nodes (n=1–2). BlackBOX surfacing them in `parser_errors` is the correct consumer of this behavior.
2. **TS vs TSX:** same upstream org hosts `tree-sitter-typescript` (covers `language_typescript` + `language_tsx` — package exports both). Grammar-identity: `.tsx` MUST use `language_tsx` (JSX production).
3. **Normalization:** each grammar emits its own node-type taxonomy; BlackBOX normalizes to `Symbol(kind/name)` (stable) but does not unify node ids (by design — node ports are parser-version scoped, not cross-run).
4. **Locations:** `Point` (row/col) + `Range` (bytes) exist in py-tree-sitter API (S3 class table) but adapters only emit line-spans today — byte offsets are computed downstream by IR helpers, not by tree-sitter.
5. **Incremental/memory:** docs claim keystroke-scale efficiency; equal-size comment experiments (Phase 4.1/4.2) showed python-grammar O(N²) quadratic (now mitigated by comment blanking — unrelated to this phase).

## Conclusion
No new external dependency discovered; no architecture change mandated. TSX+error surfacing stays additive. Instrumental work (Syntax Matrix, Isolation, Perf) below proves behavior with docs + local runs.
