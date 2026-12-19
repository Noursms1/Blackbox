# PHASE 2.1.1 JAVA DIAGNOSTICS (2026-11-07)

Called via `parse_with_ts('java', code)` (same path as `cli.scan()`):

| Case | code | errors | syms | FileFacts.parser_errors (populated via registry) |
|------|------|--------|------|--------------------------------------------------|
| Valid | `class Hello { void run() {} }` | 0 | Hello, run | none |
| Missing brace | `class Hello { void run() ` | **1 ERROR** | [] | syntax_error 1 |
| Missing semicolon | `class Hello { int x = 1 }` | **0** | Hello | none |
| Bad method | `class Hello { void run( {} }` | **0** | Hello, run | none |

**Explanation of earlier errors=0:** tree-sitter is *robust* (S1 docs) — some error shapes (missing `;`, malformed params) still yield a usable tree with **no ERROR nodes** (error recovery consumed them). Missing-brace surfaces as `ERROR` (1 node, start (0,0)). Our surfacing is correct: we report what `root_node.has_error`/ERROR-nodes say; tolerant errors legitimately produce 0. **No silent fallback** — all paths stay `TREE_SITTER`.
