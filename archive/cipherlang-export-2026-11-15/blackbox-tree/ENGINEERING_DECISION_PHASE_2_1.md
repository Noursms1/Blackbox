# ENGINEERING DECISION — PHASE 2.1 (2026-11-07)

**Status: ACCEPTED** — TSX + error surfacing remain embedded in the frozen IR; Graph remains deferred.

## Decision (minimally additive)
- **TSX:** load `language_tsx` as its own `AST_LANGS` entry; route `.tsx → tsx`. No IR change.
- **Syntax errors:** count `ERROR/MISSING` nodes in `parse_with_ts`; publish into `FileFacts.parser_errors[{grammar, version, cause, kind=syntax_error}]` + log. File stays `parser_status=OK` (symbols preserved).
- **Empty-file marker fix:** file-level method/tier from `adapter_id` when symbols empty (prevents false `REGEX` on valid-but-empty TS file).
- **IR 1.0.0-phase3:** untouched (no field changes).
- **Rejected alternatives:** (1) Defer TSX to later — rejected: JSX files are the highest-frequency TSX case; grammar exists, cost is one config row + tests. (2) Hide these errors behind Regex — rejected: fails Rule-4 spirit (honest provenance/C1). (3) Add Graph now — rejected: still gate-kept by Paper-03 decision process.

## Evidence it works
- TSX fixture `Hello` extracted; TS `b.ts` TIER_A; `bad.py` error surfaced as `syntax_error` (not hidden).
- Full suite 75/71+4 new → **75/75 OK**.
- Demo scan regression identical (8 files/19 symbols).
