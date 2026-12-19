# RESEARCH REVIEW — BLACKBOX AI Agent (2026-11-07)

**Question:** Should BLACKBOX add a local-first AI orchestrator layer that interprets AST/IR/provenance without changing the parser engine or IR 1.0.0-phase3?
**Tooling disclosure:** `paper-lantern explore_approaches` **NOT available** in this environment (no binary in PATH). Research uses official docs + project experiments only. No DOI invented.
**Environment identity:** A. Dev = Android kernel aarch64 container, Python 3.12.3, `/root/projects/Blackbox`. B. Termux = NOT detected (no `/data/data/com.termux`). C. CI/test = this container.

## Sources (verified)

| # | Title | Publisher | Date | URL | Relevance |
|---|-------|-----------|------|-----|-----------|
| S1 | Tree-sitter (Introduction) | Tree-sitter Project | 2026-11-07 | https://tree-sitter.github.io/tree-sitter/ | incremental + robust + C11 |
| S2 | Using Parsers | Tree-sitter Project | 2026-11-07 | https://tree-sitter.github.io/tree-sitter/using-parsers/ | parser API shape |
| S3 | py-tree-sitter 0.26.0 (`__version__=‘0.26.0’`, `LANGUAGE_VERSION=15/MIN=13`) | Tree-sitter Project | 2026-11-07 | https://tree-sitter.github.io/py-tree-sitter/ | ABI compat + API |
| S4 | 5 underlying research papers (incremental, scanning, parsing, analysis, error recovery) listed in S1 | Berkeley/UMN (listed) | cited in docs | leads only; NOT retrieved — no bibliographic detail claimed | research lineage |
| S5 | LSP Specification v3.18 | Microsoft | 2026 | https://microsoft.github.io/language-server-protocol/ | negative scope (not needed for this phase) |

## Findings
1. **Error recovery:** "Robust enough to provide useful results even in the presence of syntax errors" (S1) — explains Java's `ERROR`-free tolerant result above; C++/TS surface `ERROR` nodes (n=1–2). BlackBOX surfacing them in `parser_errors` is the correct consumer of this behavior.
2. **Grammar availability is not universal:** S1 lists grammars per language; absence is a deployment fact (here: Termux reported missing `tree_sitter_php`/`cpp`/`typescript`/`csharp` in user's env). An agent must *detect* absence, never *invent* it.
3. **Normalization:** each grammar emits its own node-type taxonomy; BlackBOX normalizes to `Symbol(kind/name)` (stable) but does not unify node ids (by design — node ports are parser-version scoped, not cross-run).
4. **Locations:** `Point/Range` in binding API but adapters emit line-spans only. IR byte helpers compute offsets downstream (already shipped).
5. **Incremental/memory:** docs claim keystroke-scale efficiency; equal-size comment experiments (Phase 4.1/4.2) showed python-grammar O(N²) quadratic (now mitigated by comment blanking — unrelated to this phase).
6. **Local-first LLM on Termux:** on-device inference needs a model download (hundreds MB–GB) + RAM that a phone likely lacks for useful agents; `ollama`/`llama.cpp` Termux builds exist but add download/maintenance cost an offline static analyzer doesn't need today. An *external* provider would violate local-first unless explicitly consented.

## Conclusion
No new external dependency discovered; no architecture change mandated. AI must stay an *interpretive* layer over IR facts, never a producer of facts. Design A (standalone agent package) is the only option honest to IR frozen + local-first.
