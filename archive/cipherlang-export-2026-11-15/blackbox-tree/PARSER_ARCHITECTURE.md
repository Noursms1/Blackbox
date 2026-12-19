# PARSER ARCHITECTURE (Phase: TSX + Error surfacing)

`cli.scan()` → `adapters/registry.collect_facts()` → `adapters/base.parse_with_ts()`.

- AST_LANGS: 9 entries (python, javascript, typescript, **tsx**, php, java, c, cpp, csharp).
- tsx uses `language_tsx` (JSX grammar) — `.tsx → tsx`, `.ts → typescript`, else JS.
- Syntax errors: `tree-sitter` ERROR/MISSING nodes → `FileFacts.parser_errors[{grammar, version, cause, kind: syntax_error}]` + log. File stays `OK` with symbols extracted; fallback never hides an error.
- Evidence per file/symbol carries `extraction_method` + `provenance_tier` (unmeasured provenance labels).
- ABI snapshot (`abi_status`) includes tsx version `0.23.2`.
