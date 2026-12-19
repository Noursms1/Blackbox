# Research — BLACKBOX

**Date of research program:** 2026-11-06  
**Research-driven loop:** INSPECT → RESEARCH → PLAN → IMPLEMENT → TEST → VERIFY → DOCUMENT → RELEASE  
**Environment:** Android Termux (local-first, no cloud dependence for analysis), Python 3.12, tree-sitter 0.26.0

> **Tooling disclosure (mandatory):** The directive requested use of `paper-lantern explore_approaches`. **That tool is NOT available in this environment.** I have NOT used it and do NOT claim its outputs. Work below uses: [Official-Docs] official documentation of the tools themselves, [Project-Experiment] reproducible experiments run inside this repository, and [Agent-Inference] engineering judgments clearly labelled as such. No references, authors, or DOIs have been invented. Every bibliographic entry in `references.bib` is verifiable at its URL.

## Evidence labels used throughout
- **[Published-Research]** — peer-reviewed paper or archival source
- **[Official-Docs]** — official project documentation / specification
- **[Project-Experiment]** — result reproduced inside this repo (command + output in the paper)
- **[Agent-Inference]** — recommendation or interpretation by the agent (not a fact)

## Index
| # | Paper | Status |
|---|-------|--------|
| 01 | [Multi-Language Code Intelligence](01_multi_language_intelligence.md) | **COMPLETE — this iteration** |
| 02 | [Legacy Code Understanding](02_legacy_code_understanding.md) | Skeleton (next) |
| 03 | [Dependency Graph Intelligence](03_dependency_graph_intelligence.md) | Skeleton (queued) |
| 04 | [Compatibility Bridge Architecture](04_compatibility_bridge.md) | Skeleton (queued) |
| 05 | [Behavioral Equivalence](05_behavioral_equivalence.md) | Skeleton (queued — critical path) |
| 06 | [Legacy Modernization Intelligence](06_legacy_modernization.md) | Skeleton (queued) |
| 07 | [Secure Local-First Code Analysis](07_secure_local_analysis.md) | Skeleton (queued) |

Support files: [RESEARCH_ROADMAP.md](RESEARCH_ROADMAP.md) · [references.bib](references.bib) · [architecture_decisions.md](architecture_decisions.md) · ADRs in `../docs/adr/`

## What this folder is NOT
- It is not evidence that BLACKBOX supports every language production-ready.
- A passing small test is not proof of full-language correctness. Provenance is always reported per-fact (`TIER_A / TREE_SITTER` vs `TIER_B / REGEX`; both **unmeasured provenance labels**, not accuracy — legacy fields `confidence 0.95/0.55–0.60` are those tier markers; no Ground Truth exists). See C1 correction in Paper 01.
- Papers constrain bigger architectural changes: no large rewrite is executed before its paper + ADR are reviewed.
