# PROJECT ADAPTER CONTRACT — P1 (Documentation Only)

**Mission lineage:** `BLACKBOX-COMMAND-CENTER-001` (P1) · **Baseline:** `6143350` · **Status:** PROPOSED contract (doc only) · **Gate 5:** CLOSED  
**Executable code:** NONE. **Service changes/migration/ENC/keys:** NONE.

> **Authority rule.** This contract governs how the Command Center integrates projects via adapters. It grants no execution rights. **Code and canonical docs win on conflict — report conflicts.** Windows is the primary execution environment; Android/Linux is development/monitoring only where explicitly authorized.

## 1. Project identity & fingerprinting
Adapter record (per project):
```text
{ project_id (immutable), name, version, root (verified path),
  technology, repository (git short HEAD fingerprint),
  capabilities[], endpoints[], health_method, permissions[],
  supported_operations[], integration_status }
```
- `project_id` immutable; renaming = new record, old retained with history.
- Identity roots are **verified** (exists, git fingerprint readable); unverified ⇒ `REGISTERED_ONLY/UNVERIFIED`.
- `integration_status` ∈ `{CONFIGURED, CONNECTED, HEALTHY, EXECUTED, VERIFIED}` — distinct, with `last_verified_at` and evidence.

## 2. Capability discovery & permission boundaries
- Discovery is **read-only evidence** (probe of declared endpoint / artifact inspection); capabilities derived from behavior, never from self-declared config alone.
- **Unknown = unavailable**, always. No capability is enabled by registration.
- Each capability declares permission scope (read/write/execute) + approval requirement; write/execute needs owner confirmation + audit.
- Cross-project data is isolated (project-bound grants); no leakage across adapters.

## 3. Health-check & integration lifecycle (verification states)
```text
REGISTERED → PROBED → CONNECTED → HEALTHY → EXECUTED → VERIFIED
```
- Each transition requires evidence (probe result + timestamp + source). Failure skips forward.
- Offline/unreachable ⇒ `OFFLINE` recorded explicitly (never faked as healthy/demo).
- Executed ≠ Verifiable: result claims require independent verification (BLACKBOX), separate from adapter self-report.

## 4. Adapter isolation & failure handling
| Failure | Handling |
|---|---|
| probe timeout/dead | `OFFLINE`, capabilities forced unavailable, evidence kept |
| partial capability | `CONNECTED_LIMITED` only for the verified subset; rest unavailable |
| contradictory status | `CONTRADICTED`, quarantine from verified views, owner arbitration |
| adapter defect | adapter disabled (no core impact); core never imports adapter internals |
| permission violation | `REJECTED` + audit; no retry storm (owner-mediated) |

## 5. Version compatibility
- Adapter declares `min_core_version`/`max_core_version`; mismatch ⇒ adapter stays `OFFLINE/UNVERIFIED`, core unaffected.
- Unknown fields in records are ignored-forward; breaking changes require contract version bump.

## 6. Audit requirements
- Every registration, probe, transition, permission grant, and operation appends to hash-chained audit (reuse `agent.registry.AuditLog` pattern): `{project_id, actor, action, evidence_ref, ts, prev, hash}`.
- No secrets/tokens in records. Append-only; corrections are new records.

## 7. Prohibitions
No builtin bypass (no unrestricted shell, no direct protected-file writes, no public exposure), no ENC/key generation, no production migration, no Gate 5 actuation. Gate 5 remains CLOSED. **No part of this contract authorizes implementation** — P2+ requires separate phases and owner approval per stage.
