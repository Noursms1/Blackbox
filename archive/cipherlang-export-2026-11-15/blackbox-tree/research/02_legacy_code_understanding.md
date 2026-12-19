# Research Paper 02 — Legacy Code Understanding (Skeleton)

**Status:** NOT STARTED — skeleton only (2026-11-06). This file is intentionally a plan, not findings. Do not cite as evidence.

## Research questions (draft)
- Which of Business Rules / Data Flow / Control Flow / Global State / Hidden Coupling / Side Effects can be extracted automatically per legacy language, and with what confidence?
- Which need human review (e.g., COBOL PIC/VALUE semantics, FoxPro macro substitution, VB6 COM interop)?

## Planned method
For each of COBOL, VB6, Classic ASP, Delphi/Pascal, PowerBuilder, FoxPro, Fortran: inventory language constructs → map to IR capabilities from Paper 01 → prototype + fixture tests in `samples/demo` → label each extraction `automatable` / `human-review-required`.

## Alternatives to compare (when started)
- Program slicing, data-flow analysis, control-flow graphs, rule-mining from comments, LLM-assisted summarization (later, with provenance).

## Dependencies
Paper 01 (extraction quality) → Paper 03 (graph). No engine change until skeleton is expanded and reviewed.
