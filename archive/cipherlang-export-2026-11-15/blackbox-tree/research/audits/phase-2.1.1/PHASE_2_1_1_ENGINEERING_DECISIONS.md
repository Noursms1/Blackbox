# PHASE 2.1.1 ENGINEERING DECISIONS (2026-11-07)

**Status: ACCEPTED** — TSX + error surfacing remain embedded; IR untouched.

- **TSX:** load `language_tsx` as own `AST_LANGS` entry; route `.tsx → tsx`.
- **Syntax errors:** ERROR/MISSING nodes → `parser_errors[{grammar, version, cause, kind=syntax_error}]` + log. File stays `parser_status=OK` with symbols preserved.
- **Empty-file marker fix:** file-level method/tier from `adapter_id` when symbols empty (fixes false REGEX).
- **IR 1.0.0-phase3:** untouched (no field changes).
- **Rejected:** defer TSX (worse gap), Regex hide errors (violates honesty), Graph now (gate-kept by Paper-03 process).
- **Options that were NOT needed:** LSP (deferred), compiler-AST (deferred), sidecar store (deferred).
