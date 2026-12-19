# PREMORTEM REPORT TEMPLATE — Manual / Level 1

> **Non-authoritative template.** Level 1 = manual, read-only analysis; **no Fabric/agent dispatch, no runtime, no Gate 5 action**. Every claim carries evidence + verdict. `COMPLETED != VERIFIED`. Never include secrets/tokens/credentials. Code/canonical docs win on conflict.

## Companion artifact
- Transcript: `premortem-transcript-[YYYYMMDDThhmmssZ].md` (chronological steps, sources consulted [paths/commands], decisions, observations vs inferences labeled).

---
## 1. Header
- **report_id:** `premortem-report-[timestamp]`
- **mission_id / request:** 
- **timestamp_utc:** 
- **analyst:** 
- **baseline_head:** `6143350` (verify at run time) | actual: 
- **git_working_tree:** (summary; note pre-existing modified/untracked files)
- **gate_5:** CLOSED
- **authorization_level/scope:** Level 1, read-only/manual, dispatch=FORBIDDEN
- **overall_verdict:** (and confidence limits)

## 2. Executive Summary
- Most likely failure:
- Most dangerous failure:
- Critical single point of failure:
- Key hidden assumptions:
- What is verified vs unverified (honest):

## 3. Mission Context
- **Trigger:** (mandatory/strong/none) — exact phrase:
- **What (plan/system/change):**
- **Who (affected parties):**
- **Success criteria (measurable):**
- **Scope in / out:**
- **Context items:** (each labeled `VERIFIED_CONTEXT | INFERRED_CONTEXT | UNVERIFIED_CONTEXT`, with source)

## 4. Verified Project Baseline
| Item | Source (path/command) | Result | Evidence/hash | Verdict |
|---|---|---|---|---|

## 5. Agent / Participant Matrix (per participant — no inference)
| Participant | Identity/endpoint/process | Auth | Last heartbeat | Last successful task | Evidence source | Classification | Supported capabilities (proven) | Limitations | Participated? | Exclusion reason |
|---|---|---|---|---|---|---|---|---|---|---|
> Classes: `VERIFIED_CONNECTED|CONNECTED_LIMITED|REGISTERED_ONLY|IDLE/STALE|OFFLINE|UNVERIFIED|UNSUPPORTED`. Heartbeat≠capability; history≠current; per-agent evidence only.

## 6. Failure Scenarios
For each:
- **failure_id:** F-
- **description:** (specific, project-tied)
- **root_cause:**
- **assumption:**
- **evidence:** (ref) — verdict: `VERIFIED|PARTIAL|UNVERIFIED|REJECTED`
- **likelihood (1-5, assessed):**  **impact (1-5):**  **detectability (1-5):**
- **earliest_warning_signal:**
- **affected_component / risk_domain:**
- **proposed_mitigation:**
- **residual_risk:**
> Ratings are assessed relative signals, not calibrated probabilities. No generic filler risks.

## 7. Evidence Validation Results
| Item/claim | Source/producer | Linkage (task/mandate/ref) | Integrity checks (identity, evidence ref, HMAC-not-alone, etc.) | Verdict | Notes |
|---|---|---|---|---|---|
> Unattributed/unlinked ⇒ `REJECTED` or untrusted; excluded from verified conclusions.

## 8. Guardian Review (bounded independence)
- **verdict:** `SECURITY_ACCEPTED | SECURITY_PARTIAL | SECURITY_REJECTED`
- **reviewed:** auth gaps, identity confusion, credential/secret exposure, isolation/trust boundaries, Gate bypass risk, provisioning≠installation, registration≠runtime, connection-data≠connectivity, Gate 5 preserved.
- **findings:**
- **independence limit:** Guardian is a fabric worker (same host/fabric trust domain; B4) — **cannot** grant permissions/approve/open Gate 5. Owner + guards + independent evidence remain authoritative.

## 9. Failure Dependency Graph
- **Nodes:** (failures/components)
- **Edges:** `A -> B` because … [**verified relationship** | **hypothesis** + basis]
- Highlights: cascading failures, hidden dependencies, SPOFs, recovery/trust-boundary gaps.

## 10. Synthesis
- Most likely failure:
- Most dangerous failure:
- Hidden assumptions:
- Cascading paths / SPOFs:

## 11. Revised Plan (recommendations only — no execution)
| risk_id | proposed_change | technical_reason | required_evidence | acceptance_criteria | regression_tests | dependencies | required_authorization | rollback | class |
|---|---|---|---|---|---|---|---|---|---|
> class: `DOCUMENTATION_ONLY|TEST_REQUIRED|CODE_CHANGE_REQUIRED|ARCHITECTURAL_CHANGE_REQUIRED|OWNER_DECISION_REQUIRED`. Recommendations, not orders.

## 12. Pre-Execution Checklist
- [ ] Baseline verified (HEAD/status) and preserved
- [ ] Canonical docs/code consulted; conflicts reported
- [ ] Evidence gathered per claim; no fabricated connectivity/results
- [ ] Authorizations explicit per action; Gate 5 CLOSED
- [ ] No secrets in artifacts

## 13. Docker Connection Provenance (only if in scope; no Docker ops in L1)
| State | Evidence (or “not evidenced”) | Verdict |
|---|---|---|
| 1. CONNECTION_DATA_PROVIDED (source recorded) |  |  |
| 2. CONNECTION_DATA_CONSUMED (consumer recorded) |  |  |
| 3. DOCKER_ENDPOINT_REACHED |  |  |
| 4. DOCKER_ENGINE_IDENTIFIED |  |  |
| 5. CONTAINER_IDENTIFIED |  |  |
| 6. CONTAINER_STATE_VERIFIED |  |  |
| 7. APPLICATION_HEALTH_VERIFIED |  |  |
> Never advance without evidence. No secrets/tokens/fingerprints exposed beyond safe hashes if needed.

## 14. Unresolved Questions
- 

## 15. Authorization Requirements
- (explicit owner decisions/approvals needed; none implied)

---
*End of template. Lifecycle mapping & constraints: see `PREMORTEM_CAPABILITY.md` and `MISSION_LIFECYCLE.md` (closed set).*
