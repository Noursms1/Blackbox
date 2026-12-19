# Path Consistency Note (Phase 4.5 closure)

- `scripts/termux_validate.py: PHASE = "phase-4.4"` → all runtime evidence lands in `research/audits/phase-4.4/raw/` (canonical store for device runs).
- **Phase 4.5 is the canonical *evidence* location** for this gate (`research/audits/phase-4.5/`). Its `raw/device_acceptance.json` mirrors the 4.4 result as `NOT PERFORMED` (no forked numbers).
- No code changed in this closure — documentation only (Task 2 rule).
- Direction: do not "move" 4.4 raw into 4.5; copy is fine only for NOT-PERFORMED placeholders. A real device run will produce fresh 4.4 JSONs; the summary copies then flow to 4.5.
