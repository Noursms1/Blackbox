# PHASE 2.1.1 APPROACH COMPARISON (2026-11-07)

| # | Approach | Anatomy | Pros | Cons | Cost | Decision |
|---|----------|---------|------|------|------|----------|
| A | Inline `language_tsx` + surface errors (this phase) | +1 AST entry; `registry` route `.tsx→tsx`; `parse_with_ts` returns `syntax_errors`; `registry` records `parser_error` | additive, ~15 LOC, no IR change, error honesty | TSX cls-taxonomy min subtype (interface etc. already there) | Low | **Adopted** |
| B | Remove TSX→TS merge, ship only when needed | unchanged | less config churn | leaves JSX gap deliberately | Low | Rejected (deliberate gap worse than A) |
| C | Sidecar error store (separate DB) | new subsystem | finer dedup | overbuilt for pilot | High | Deferred with Graph |

## Alternative not pursued
Regex hides syntax errors (violates C1). Compiler-AST per language rejected in Phase 2 (toolchain matrix).
