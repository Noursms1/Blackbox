# PREMORTEM CAPABILITY — Level 1 (Manual, Read-Only)

**Mission:** `BLACKBOX-PREMORTEM-L1-001` (preflight/plan lineage) · **Status:** PROPOSED Level-1 capability spec (doc only) · **Gate 5:** CLOSED  
**Runtime:** NONE. **Capability registration:** NONE. **Trigger engine:** NONE. **Fabric/agent dispatch:** NONE. **Agent provisioning:** NONE. **UP-U2 implementation:** NONE. **Aimove/Docker ops:** NONE.

> **Authority & routing rule (NON-NEGOTIABLE).** This document is **NOT** a single source of truth and grants **zero** execution rights. Registration/documentation of Premortem **does not** grant permissions. Before any conclusion or action, consult canonical code/docs (`agent/README.md`, `agent/docs/*`, `src/fabric.ts`, `bridge.py`, `soval.py`). **Code and canonical docs win on conflict — report conflicts.** No evidence → no `VERIFIED`.

## 1. Purpose & ownership
Premortem is a **proactive failure-analysis capability owned by the Internal AGENT** (supervises; does not gain unrestricted authority). It identifies how plans/changes/engineering phases could fail *before execution*, producing evidence-linked reports. It is **not** a new/competing agent, not a runtime, not a Fabric replacement, not a BLACKBOX verifier replacement, and not an approval/Gate-5 authority. **Owner authorizes.**

## 2. Level-1 scope (this phase)
- Authorized (on explicit owner execution approval): create/maintain this doc and `PREMORTEM_REPORT_TEMPLATE.md` under `agent/docs/`; manual premortem analysis as a **Level-1, read-only, human-driven** activity producing drafted findings (no dispatch).
- Forbidden: runtime, registration, trigger engine, Fabric dispatch, provisioning, UP-U2 impl, Aimove changes, Docker operations, git commit/push, protected-source edits, service/package/migration/sync actions.

## 3. Trigger guidance (design reference; no engine in L1)
- **Mandatory:** “Run a premortem”, “Premortem this”, “What could kill this?”, “Future-proof this”, “Stress test this plan”, “Find the blind spots”.
- **Strong:** “What could go wrong?”, “Poke holes in this”, “Where will this break?”, “What am I missing?”
- **Non-trigger:** plain text edits or informational Q&A ⇒ **no premortem mission invoked**. Missing What/Who/Success ⇒ stop and ask.

## 4. Lifecycle mapping (closed set — B3-3)
Premortem workflow phases are **internal analysis phases** and **MUST NOT** create new mission states. Closed mission lifecycle (`MISSION_LIFECYCLE.md` §2): `PROMPT_READY, AWAITING_APPROVAL, DISPATCHED, ACKNOWLEDGED, RUNNING, COMPLETED, VERIFIED, FAILED, REJECTED, CANCELLED, MANUALLY_DISPATCHED`. Undefined states (e.g. `PENDING_RELEASE_MEMO`) are **illegal**. `COMPLETED != VERIFIED`. No auto-approval on timeout.

| Premortem phase | Mission state mapping | L1 meaning | Dispatch |
|---|---|---|---|
| REQUEST_RECEIVED / TRIGGER_VALIDATION | pre-mission intake (or `REJECTED` if non-applicable) | evaluate trigger/scope | no |
| CONTEXT_GATHERING / CANONICAL_SOURCE_VALIDATION / FRAMED / RAW_PREMORTEM / ANALYSIS_TASK_PLANNING | `PROMPT_READY` (→ `AWAITING_APPROVAL` only if Level≥2/sensitive dispatch, N/A in L1) | gather What/Who/Success + engineering baseline; classify `VERIFIED/INFERRED/UNVERIFIED_CONTEXT`; consult canonical sources; frame tracks/eligibility; plan (manual) | no |
| PARALLEL_AGENT_ANALYSIS | **L1 FORBIDDEN.** Future: `DISPATCHED/MANUALLY_DISPATCHED → ACKNOWLEDGED → RUNNING` per subtask via verified adapter | L1 = manual analysis only; never fabricate parallelism; missing agent ⇒ partial/explicit | **no (L1)** |
| EVIDENCE_VALIDATION / GUARDIAN_REVIEW / SYNTHESIZING | `RUNNING` → `COMPLETED` | validate evidence & classify; Guardian `SECURITY_ACCEPTED/PARTIAL/REJECTED` (cannot grant/open Gate 5; independence bounded); synthesize (verified edges vs hypotheses) | no |
| REPORT_GENERATED | `COMPLETED` (SELF_REPORTED until independently checked) | produce report+transcript; no secrets | no |
| OWNER_REVIEW / DELIVERED | `COMPLETED` → `VERIFIED` only with independent evidence; else not VERIFIED | owner decides; no production action | no |

Illegal: any transition outside `MISSION_LIFECYCLE.md` §2, auto-approval, `VERIFIED` without evidence, any `DISPATCHED` without verified/confirmed delivery.

## 5. Evidence & claim classification
- **Claim classes:** `VERIFIED | PARTIAL | UNVERIFIED | REJECTED` (and `SELF_REPORTED/PARTIALLY_VERIFIED/CONTRADICTED` where applicable per `INDEPENDENT_VERIFICATION.md`). Missing evidence ⇒ not VERIFIED. Rejected/unattributed analyses excluded from verified conclusions.
- **Integrity checks (when applicable):** identity, task linkage, mandate, payload/evidence refs, HMAC/signature *as implemented* (HMAC **alone** ≠ content or authorization proof), message/nonce/expiry/lease where they actually exist. Unlinked or unattributable results ⇒ `REJECTED`/untrusted.
- **Participants (per-agent, never inferred):** `VERIFIED_CONNECTED | CONNECTED_LIMITED | REGISTERED_ONLY | IDLE/STALE | OFFLINE | UNVERIFIED | UNSUPPORTED`. Heartbeat ≠ capability; history ≠ current connection; one agent’s success ≠ others’. OFFLINE/UNVERIFIED ⇒ blocked (no silent fallback).
- **Context labels:** `VERIFIED_CONTEXT | INFERRED_CONTEXT | UNVERIFIED_CONTEXT`. No critical conclusion from unverified context alone.

## 6. Docker connection provenance (separated states)
AIMove may provide connection data, but states are **distinct and evidenced independently** (no secrets/tokens in reports; safe fingerprints only):
1. `CONNECTION_DATA_PROVIDED` → 2. `CONNECTION_DATA_CONSUMED` → 3. `DOCKER_ENDPOINT_REACHED` → 4. `DOCKER_ENGINE_IDENTIFIED` → 5. `CONTAINER_IDENTIFIED` → 6. `CONTAINER_STATE_VERIFIED` → 7. `APPLICATION_HEALTH_VERIFIED`.
**Rule:** never advance a state without evidence. Knowing an endpoint ≠ connectivity/success. Level 1 performs **no Docker operations**.

## 7. Fabric/B4 constraints (current verified facts — L1 dispatch forbidden)
- Fabric binds **`127.0.0.1` only** (`/root/projects/Aimove/src/fabric.ts:658`, loopback). Not a network-exposure finding, but **local surfaces exist**.
- `POST /tasks` accepts `kind:"sh"` commands (≤8000 chars) **with no auth** → local command-exec surface via workers. `POST /provision` HMAC is **verify-if-present / failure-open** when absent. `POST /notify` unauthenticated. CSRF/local browser drive-by is a risk on-device.
- **L1 rule:** Premortem **MUST NOT dispatch** to Fabric or agents. No `DISPATCHED` claims. If information is ever relayed manually, use `MANUALLY_DISPATCHED` semantics **only with explicit owner confirmation**; never fabricate ACK/dispatch. Any future automated dispatch requires owner-approved B4 hardening (mandatory HMAC/nonce/expiry or strict allowlisted templates) + a verified adapter — **separate authorized mission**, outside protected sources.

## 8. Guardian review (bounded independence)
Guardian may return `SECURITY_ACCEPTED | SECURITY_PARTIAL | SECURITY_REJECTED` and review auth/secret/isolation/trust-boundary/Gate risks (including provisioning ≠ installation, registration ≠ runtime, connection-data ≠ connectivity). Guardian **cannot** grant permissions, approve owner actions, or open Gate 5. Independence is **bounded** (guardian is a fabric worker in the same host/fabric trust domain; B4 applies) — reports must state this.

## 9. Failure/risk recording (design reference)
Per scenario: `failure_id, description, root_cause, assumption, evidence, likelihood(1-5 assessed), impact(1-5), detectability(1-5), earliest_signal, affected_component, risk_domain, mitigation, residual_risk`. Distinguish **most likely / most dangerous / critical SPOF / hidden assumption / cascading**. Ratings are **assessed relative signals, not calibrated probabilities**. Dependency-graph edges marked **verified** vs **hypothesis**. Recommendations are non-executing and classified `DOCUMENTATION_ONLY|TEST_REQUIRED|CODE_CHANGE_REQUIRED|ARCHITECTURAL_CHANGE_REQUIRED|OWNER_DECISION_REQUIRED` with required evidence/acceptance/regression/auth/rollback.

## 10. Output & redaction (governed)
- L1 artifacts: this spec + `PREMORTEM_REPORT_TEMPLATE.md`. Any future filled report/transcript: `premortem-report-[timestamp].html` / `premortem-transcript-[timestamp].md` in an **owner-approved authorized path** (recommended governed location; `agent/workspace/reports/` only with explicit owner approval) — never in protected source dirs, never containing secrets/tokens/connection credentials.
- Reports must state: actual participants/exclusions+reasons, timeouts/failures, available/missing evidence, timestamp, `HEAD`, git working-tree state.

## 11. Acceptance criteria (Level 1)
See preflight AT-L1-01…08: create-only under `agent/docs/` (no overwrites, 3 pre-existing mods untouched, `HEAD=6143350` preserved), closed-set lifecycle mapping with no undefined states and `COMPLETED!=VERIFIED`, explicit no-dispatch + B4 facts, 7-state Docker provenance, complete evidence classes + HMAC-alone rejected, Gate/Guardian/owner boundaries + registration≠permission, template covers full schema. **No runtime/dispatch tests** (out of scope L1).

## 12. Regression risks & open items
- Risk: doc read as authority/permission or as enabling runtime — mitigated by banners/AT-L1-06/AT-L1-03.
- Open (blockers to runtime, tracked): UP-U2→U4→U5→U6 substrate, B4 hardening + verified adapter, guardian escalation-consumer verification, owner-approved report path, explicit per-phase implementation authorization. **No item here authorizes execution.**

