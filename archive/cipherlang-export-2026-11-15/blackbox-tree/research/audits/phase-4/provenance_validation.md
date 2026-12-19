# Provenance Validation (Phase 4.7)

Chain verified end-to-end for every file/symbol/dependency:

```text
adapters.collect_facts()
  (extraction_method implied by source; tier TIER_A/B from source; parser_status + adapter_id + parser_errors)
    → ir.to_ir_symbol() (stable_id, method, tier, status, confidence=NULL-or-target-bound)
      → cli._facts_to_legacy() (extraction_method TREE_SITTER/REGEX, provenance_tier TIER_A/B)
        → JSON: files[].{extraction_method, provenance_tier, parser_status, adapter_id, parser_errors, notes}
        → Markdown: provenance columns (استخراج/طبقة) + "أخطاء المحلل / fallback" section
```

## Test evidence (`test_end_to_end_provenance`)
- JSON: every file asserts the 4 provenance keys present; `a.py=TREE_SITTER/TIER_A`, `b.cbl=REGEX/TIER_B`; per-symbol `extraction_method`/`provenance_tier` asserted.
- Markdown: asserts `TIER_A`, `TIER_B`, and the fallback heading present.
- Symbols independently: `test_ir_exports` + `test_t3_provenance_propagation` validate IR-level fields.
- Dependencies (imports): `imports_ir[]` carries `target/source/extraction_method/provenance_tier/confidence_target` per import (tier never dropped in JSON).

## What is NOT yet carried (honest gaps)
- `sym_edges` (graph call edges) do not yet carry per-edge tier (graph.py name-matching limits). File-level tier is present; edge-level tier will come with Paper 03 (graph intelligence), not faked here.
- `confidence` numeric is a **target bound** (0.95/0.6) or `None` — never a measured rate (C1). Markdown/JSON label it as such via the provenance note.
