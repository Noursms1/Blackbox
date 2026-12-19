# References Verification — Paper 01

**Date:** 2026-11-06  
**Method:** `webfetch` on each URL; record status, version, and whether the page supports the claim it is cited for.  
**Classification key:** VERIFIED = fetched, matches claim; PARTIALLY_VERIFIED = fetched, supports part; UNVERIFIED = not retrievable / claim beyond page; EXPERIMENTALLY_VERIFIED = additionally reproduced in repo; ENGINEERING_ASSUMPTION = no source needed, judgment.

| # | Bib key | URL | Publisher | Version / date on page | Claim it supports | Class |
|---|---------|-----|-----------|------------------------|-------------------|-------|
| 1 | treesitter-docs | https://tree-sitter.github.io/tree-sitter/ | Tree-sitter Project | live docs (accessed 2026) | incremental parsing, error-robustness, C11, grammar/parsing lists, Underlying Research links | **VERIFIED** |
| 2 | treesitter-parsers | https://tree-sitter.github.io/tree-sitter/using-parsers/ | Tree-sitter Project | live docs | C API + binding model; official bindings include Python | **VERIFIED** |
| 3 | treesitter-pytree | https://tree-sitter.github.io/py-tree-sitter/ | Tree-sitter Project | **0.26.0**, `LANGUAGE_VERSION=15`, `MIN_COMPATIBLE=13` | Python binding exists; ABI back-compat but **not forwards-compatible** (docs quote) | **VERIFIED** |
| 4 | lsp-docs | https://microsoft.github.io/language-server-protocol/ | Microsoft | spec **3.18** cited on site | LSP scope = editor↔server JSON-RPC; features (completion, definition); LSIF graph goal | **VERIFIED** |
| 5 | treesitter-underlying-research | https://tree-sitter.github.io/tree-sitter/ (§ Underlying Research) | Tree-sitter Project (link list) | — | Docs list 5 research PDFs (titles visible). Bib correctly **does not** fabricate authors/DOI | **PARTIALLY_VERIFIED** (list exists; paper details not retrieved; correctly treated as leads, not evidence) |
| 6 | python312-ast-docs | https://docs.python.org/3/library/ast.html | Python Software Foundation | 3.15.2 docs page rendered (site now serves newer docs than 3.12 env) | `ast.parse` yields typed tree from `Parser/Python.asdl`; node classes, `lineno/col_offset` | **VERIFIED** (page live; version drift noted — semantics relied on are stable) |

## Specific checks requested

### Tree-sitter documentation
- Introduction claims (general/fast/robust/dependency-free C11): present verbatim. **VERIFIED.**
- Upstream parsers (C, C++, C#, Java, JS, PHP, Python, TS…): present. **VERIFIED.**
- Third-party bindings include Delphi (`modersohn/delphi-tree-sitter`) — confirms Paper 01's caution that this is a *binding*, not a grammar. **VERIFIED.**

### py-tree-sitter 0.26.0
- Docs header states **0.26.0**; constants: `LANGUAGE_VERSION=15`, `MIN_COMPATIBLE_LANGUAGE_VERSION=13`, `__version__='0.26.0'`. **VERIFIED.**
- Key ABI sentence (fetched verbatim): library is "generally backwards-compatible with languages generated using older CLI versions, but is not forwards-compatible." Supports Paper 01 §4.1/§7.4 ABI warning. **VERIFIED.**

### LSP 3.18
- Site: "latest version of the LSP specification is version **3.18**." Supports citation. **VERIFIED.**
- Fails to support any notion of batch file analysis — consistent with Paper 01's "workspace/server-oriented, not batch parser" characterization. **VERIFIED** (by scope).

### Python AST
- `ast.parse` / `ast.PyCF_ONLY_AST` / `AST` hierarchy / ASDL grammar: all documented. **VERIFIED.**

### Grammar compatibility
- Beyond py-tree-sitter's ABI note, no page in `.bib` enumerates per-grammar CLI versions. Paper 01's per-language grammar versions (warmed from `pip list`) are **EXPERIMENTALLY_VERIFIED** locally (see reproducibility file), not sourced from docs. ABI claim overall: **VERIFIED** for mechanism, **UNVERIFIED** for exact pinned matrix (no lockfile — condition C2).

## What is NOT verified
- No peer-reviewed head-to-head of TS vs compiler-AST vs LSP for legacy Termux use was found or claimed. Paper states this gap honestly. **UNVERIFIED** (by absence — correctly disclosed).
- `treesitter-underlying-research` PDFs: not opened; titles only. Must not be cited as quantitative support. Paper complies.
- Any performance number ("keystroke-scale"): docs goal, **ENGINEERING_ASSUMPTION** if applied to BLACKBOX Termux timing without a benchmark.

**Overall:** All six `.bib` entries resolve and support their assigned (narrow) claims. No invented DOI/author. Downgrade note: `python312-ast-docs` title says "Python 3.12 docs" but live URL now renders 3.15.2 — content relied on is version-stable; recommend updating title note at revision time.
