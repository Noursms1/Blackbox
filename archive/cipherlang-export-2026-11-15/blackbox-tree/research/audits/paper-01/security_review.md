# Security Review — Paper 01 Hybrid (static analysis)

**Posture:** This review is static-only, code-reading. No untrusted file was executed. Mitigations are *proposals* (no engine change).

## 1. Invariant that holds today
- Tree-sitter path parses bytes only (`parser.parse(text.encode())`); Regex path reads text only. **No `eval`/`exec`/`__import__` of scanned content; no subprocess over scanned code.** `base.py:204` is the only parse entry. The "never executes client code" invariant holds for the current adapters.
- This is an engineering strength of Hybrid vs Compiler-AST (subprocess toolchains) and LSP (server processes). Downstream ZIP/upload work (Paper 07) must preserve it.

## 2. Risks assessed (with code pointers)

| # | Risk | Vector in current code | Severity |
|---|------|------------------------|----------|
| R1 | Parser crash on malformed source | `parse_with_ts` wrapped in `registry.py:23` try/except → falls back to Regex + note. **Good.** But Tree-sitter itself is C; a native crash would escape Python. | Medium (native surface) |
| R2 | Resource exhaustion (big/deep file) | No per-file time/memory budget. `_walk` (base.py:166) recurses over every node; `text.encode()` materializes bytes; `_MAX_FILE=2MB` exists only in `cli.collect`, **not** in `collect_facts`. A 100MB minified JS → tree of millions of nodes + O(n²) call scans (`registry.py:61`, `_external_per_symbol` re-scans). | **High** (Termux RAM) |
| R3 | Recursion depth (nested input) | `_walk` + `_first_ident` recurse without `sys.setrecursionlimit` guard; deeply nested expression → `RecursionError` (caught as AST failure → Regex; safe but slow). | Medium |
| R4 | Symlink / loop traversal | `cli.collect` uses `os.walk` without `followlinks=False` explicit + skips only `_SKIP_DIRS` (.git/venv/out…). A symlink to `/` or a cyclic link → unbounded walk. | Medium |
| R5 | Path traversal (output) | `scan()` writes `outdir / "blackbox-report.json"` (constant name — safe). No per-file path joins today. Any future ZIP/per-file export must sanitize. | Low now / High if ZIP added |
| R6 | Regex DoS (ReDoS) | Patterns in `languages.py` are hand-written; e.g. `vb6` defs with optional quantifiers over whole file with `finditer`. No timeout. Malicious input with crafted nesting could cause backtracking. | Medium |
| R7 | Heuristic misattribution | Regex scans comments/strings as code (no lexing). Over-counts calls/imports; could report a dependency that does not exist → wrong graph → wrong modernization plan. Mitigated only by tier labelling. | Medium (integrity, not RCE) |
| R8 | Info leak in reports | Reports embed file paths (`result.root`) + names; no secret scrubbing. If source contains API keys in comments, they propagate into JSON/MD reports. | Low–Medium |

## 3. Proposed limits (P1/P2, pre-conditions for any upload feature)

Enforce in `ir.py`/adapters **before** `cli.py` wiring or any Web upload (Paper 07 gate):
- **Size:** 2 MB per file (reuse `_MAX_FILE` at adapter level, not only cli), 200 MB per project, 5_000 files per scan; oversize → `parser_errors` entry, never silent truncate.
- **Time:** per-file wall-clock budget (e.g., 5 s, configurable); timeout → mark `unparsed=True` + note.
- **Memory:** per-file node cap in `_walk` (e.g., 200k nodes); exceed → degrade to Regex/file-level metrics only.
- **Depth:** iterative stack for `_walk` (or explicit depth limit ~500) — eliminate Python recursion on untrusted shape.
- **Traversal:** `os.walk(..., followlinks=False)`; resolve + confine every path under `root.resolve()` before read; skip symlinked dirs entirely or cap at root.
- **Regex:** add `regex` engine timeouts or possessive patterns reviewed per language; cap `finditer` iterations per file.
- **Reports:** redact high-entropy secret-like tokens in printed `external_calls`/`imports` (best-effort); document that reports are not secret-safe until Paper 07.

## 4. Residual posture
Even with limits, native Tree-sitter parsing of hostile input runs in-process. For the Web Dashboard phase, per-project isolation (subprocess with rlimits) should be evaluated in Paper 07 — **not** introduced piecemeal here.

**Gate:** Adapters must not be exposed to internet uploads until §3 limits are implemented and tested (see Test Strategy security tests).
