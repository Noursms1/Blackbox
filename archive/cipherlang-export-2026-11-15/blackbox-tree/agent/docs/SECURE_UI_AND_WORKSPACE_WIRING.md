# SECURE UI & WORKSPACE WIRING — P1-Spec (Design Only)

**Mission lineage:** BLACKBOX-P1-SPEC-001 · **Baseline:** `6143350` · **Status:** PROPOSED spec (doc only) · **Gate 5:** CLOSED  
**Implementation/runtime:** NONE. UI-first-phase is **read-only wiring** over existing functions; engine/fabric untouched.

> **Authority rule.** Wiring design only; every control must map to a **real** backend function or be **disabled with reason**. **Code and canonical docs win on conflict.**

## 1. Workspace requirements (deny-by-default)
- `agent/workspace/` (factory/owner isolation) may hold **owner-approved artifacts only** (redacted excerpts, manifests, reports). **No raw keys/secrets/plaintext**; path containment (`_safe_workspace`) and manifest sha integrity retained.
- Exports remain owner-approved; automatic integration into Blackbox sources denied.

## 2. Tool → UI wiring (verified = function exists and is used)
| UI element | Backend (real) | Mode |
|---|---|---|
| Monitor status | `agent.monitor.ProjectMonitor` | read-only |
| Analyze/hash snapshot | `agent.analyzer.analyze` | read-only |
| Audit view/verify | `agent.registry.AuditLog` + `soval.py verify` | read-only |
| Factory (owner) | `agent.factory.create_tool/run_tool` (workspace only) | owner-gated |
| Fabric agents/mandates | `GET /status,/tasks` (127.0.0.1:4747) | **view only**; POST/dispatch **forbidden in L1** |
| Premortem/Council | `agent/docs/PREMORTEM_*` (doc L1) | manual, no runtime |
| Bridge sync | `bridge/bridge.py out\|in` | owner-explicit only |
| Key Inspection | `KEY_INSPECTION_DESIGN.md` | **disabled until ENC-V1 (P2)** |
| Decrypt/Share excerpt | `ENC_V1_SPEC.md` §3 | **disabled until ENC-V1 (P2)** |

## 3. UI safety rules
- No control without backend; no Fabric POST/dispatch from UI in L1; no secret display/export; sensitive actions require explicit owner confirmation + audit; feature flags gate P4 read-only rollout; Gate 5 has no control surface.
