# Supported Languages (Phase: Parser Integration, 2026-11-06)

## Tree-sitter (TIER_A / TREE_SITTER — verified through `cli.scan()`)
| Language | id | Grammar | Version |
|----------|----|---------|---------|
| Python | `python` | tree-sitter-python | 0.25.0 |
| JavaScript | `js` → `javascript` adapter | tree-sitter-javascript | 0.25.0 |
| TypeScript | `.ts` → `typescript` | tree-sitter-typescript | 0.23.2 |
| TSX (JSX) | `.tsx` → `tsx` | tree-sitter-typescript (`language_tsx`) | 0.23.2 |
| PHP | `php` | tree-sitter-php | 0.25.1 |
| Java | `java` | tree-sitter-java | 0.23.5 |
| C | `c` | tree-sitter-c | 0.24.2 |
| C++ | `cpp` | tree-sitter-cpp | 0.23.4 |
| C# | `csharp` | tree-sitter-c-sharp | 0.23.5 |

Verified 2026-11-07: `a.py/b.js/c.c/d.cs` via `cli.scan()` → `TREE_SITTER/TIER_A/OK` (integration tests).

## Regex fallback (TIER_B / REGEX — heuristic, unmeasured)
| Language | id | Note |
|----------|----|------|
| COBOL | `cobol` | SECTION-based |
| VB6 | `vb6` | Sub/Function |
| ASP Classic | `asp` | Sub/Function |
| Delphi/Pascal | `delphi` | procedure/function |
| PowerBuilder | `powerbuilder` | event/function |
| FoxPro | `foxpro` | PROCEDURE/FUNCTION |
| Fortran | `fortran` | SUBROUTINE/PROGRAM (Phase-4.1 fix) |

## Python semantic equivalence (verified)
- Python defs/calls/imports symbols via `ast.walk` give the same names as tree-sitter (tested in blanking suite).

## Not claimed
No LSP/compiler-AST families today (reserved enum values, not implemented). No behavior semantics.
