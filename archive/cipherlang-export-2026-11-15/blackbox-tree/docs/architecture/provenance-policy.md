# Provenance Policy

**Rule:** `extraction_method` and `provenance_tier` are separate fields and must stay separate in code, JSON, Markdown, and UI.

| Axis | Question it answers | Values | Measured? |
|------|---------------------|--------|-----------|
| How (method) | How was this fact produced? | `TREE_SITTER`, `REGEX`, `COMPILER_AST`, `LSP` | Yes — factual provenance |
| Trust (tier) | What category of derivation produced it? | `TIER_A` tree-derived / `TIER_B` regex-derived / `TIER_C` heuristic-derived | **No — unmeasured label.** No Ground Truth corpus, no Precision/Recall/F1 study has been performed (C1). |

Legacy `confidence` numbers (`0.95` for tree-derived, `0.55–0.60` for regex-derived) are **tier markers**, not hit rates. A reader must never read "0.95" as "95% correct". Wherever the old code prints a numeric confidence, Phase-3 code keeps it as a target bound (`None` preferred; if set, the report must label it "target bound, unmeasured").

**Display rule:** Every CLI/Markdown/JSON surface shows `extraction_method` + `provenance_tier` together with the disclaimer in `cli.py` summary (`provenance_note`). UI must render the two tiers distinctly; blending them is forbidden. Strict-mode and fallback states show in `parser_status`, not by hiding rows.

**Future measurement plan (not yet run):** Curate a per-language labelled fixture corpus → compute Precision/Recall/F1 per language per tier → replace tier labels with measured intervals. Until then, ANY claim of the form "X% accurate" is a violation.
