# REA Discovery (Phase 4.3 — research-only recap, no integration)

Research deliverables live in `../phase-4.2/rea/` (`rea_discovery.md`, `architecture_comparison.md`, `integration_design.md`, `security_model.md`, `supported_formats.md`, `test_report.md`, `integration_decision.md`). This file records that Phase 4.3 did **not** integrate REA (no copy, no import, no vendoring):

- REA source: `/root/projects/NEXUS_REFORGE/core/reverse_engineering/` (11 units).
- `file_detector` 8/8 tests pass stdlib-only; `lief/pefile/capstone/androguard` absent → deep analysis `NOT_SUPPORTED` evidence (same honesty rule as TIER_B).
- Recommendation stands: **C. Plugin/Adapter** (not implemented).
- Risk re-flag: vendoring would drift from upstream; native deps need ARM validation before any landing.
