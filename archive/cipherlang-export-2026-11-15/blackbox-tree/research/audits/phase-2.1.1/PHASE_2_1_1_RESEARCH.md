# PHASE 2.1.1 RESEARCH (2026-11-07)

**Question:** Which parser approach does BLACKBOX need for TSX + error surfacing, given official docs + local experiments?
**Paper-Lantern:** NOT available (no binary in PATH). Research uses official docs only. No DOI invented.
**Env:** CN container (Python 3.12.3, `/root/projects/Blackbox`). Termux results are DEVICE-REPORTED only.

## Sources
| # | Title | Publisher | Date | URL | Relevance to BLACKBOX |
|---|-------|-----------|------|-----|------------------------|
| S1 | Tree-sitter (Introduction) | Tree-sitter Project | 2026-11-07 | https://tree-sitter.github.io/tree-sitter/ | incremental + robust + C11 |
| S2 | Using Parsers | Tree-sitter Project | 2026-11-07 | https://tree-sitter.github.io/tree-sitter/using-parsers/ | parser API shape |
| S3 | py-tree-sitter 0.26.0 (`__version__='0.26.0'`, `LANGUAGE_VERSION=15/MIN=13`) | Tree-sitter Project | 2026-11-07 | https://tree-sitter.github.io/py-tree-sitter/ | ABI compat + API |
| S4 | 5 underlying research papers (incremental, scanning, parsing, analysis, error recovery) listed in S1 | Berkeley/UMN (listed) | cited in docs | leads only; NOT retrieved — no bibliographic detail claimed | research lineage |
| S5 | LSP Specification v3.18 | Microsoft | 2026 | https://microsoft.github.io/language-server-protocol/ | negative scope (not needed for this phase) |

## Findings
- Error recovery: "Robust enough to provide useful results even in the presence of syntax errors" (S1) — explains Java's tolerance below.
- TS vs TSX: same upstream org; `tree-sitter-typescript` exports `language_typescript` + `language_tsx`. `.tsx` MUST use `language_tsx` (JSX production).
- Normalization: node IDs are per-parser; BLACKBOX normalizes to `kind/name` (correct).
- Locations: `Point/Range` in API but adapters emit line-spans only; byte offsets are computed downstream by IR (already shipped).
