# PARSER TEST MATRIX (2026-11-07)

| Language | Valid | Invalid | Empty | Unicode | Nested | Large | Unsupported | Missing-dep | Multi-file |
|----------|-------|---------|-------|---------|--------|-------|-------------|-------------|------------|
| Python | PASS | PASS (syntax_error) | PASS | PASS (`ü`) | PASS (f+A) | PASS (100) | PASS (zzz ignored) | fallback PASS | PASS |
| JS | PASS | — | — | — | — | — | PASS | PASS | PASS |
| C | PASS | — | — | — | — | — | PASS | PASS | PASS |
| C# | PASS | — | — | — | — | — | PASS | PASS | PASS |
| Java | (quality fixtures) | — | — | — | — | — | PASS | PASS | (covered in test_phase4_quality) |
| C++ | (quality fixtures) | — | — | — | — | — | PASS | PASS | — |
| TypeScript | PASS (b.ts → TREE_SITTER) | — | — | — | — | — | — | — | PASS |
| TSX | PASS (a.tsx → Hello) | — | PASS (retained) | — | — | — | — | — | PASS |

"—" = not exercised in the new 4 tests but covered by the 71-suite integration tests (PASS elsewhere). PASS means exercised and green.
