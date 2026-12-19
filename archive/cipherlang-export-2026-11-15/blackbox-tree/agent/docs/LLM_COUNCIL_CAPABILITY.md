# LLM COUNCIL CAPABILITY — Level 1 (Manual, Read-Only)

**Mission:** `BLACKBOX-LLM-COUNCIL-L1-001` (preflight/plan lineage) · **Status:** PROPOSED Level-1 capability spec (doc only) · **Gate 5:** CLOSED  
**Runtime:** NONE. **Capability registration:** NONE. **Trigger engine:** NONE. **Fabric/agent dispatch:** NONE. **Agent provisioning:** NONE. **UP-U2 implementation:** NONE. **Aimove/Docker ops:** NONE. **Council execution:** NONE (this phase = documentation only).

> **Authority & routing rule (NON-NEGOTIABLE).** This document is **NOT** a single source of truth and grants **zero** execution rights. Registration/documentation of LLM Council **does not grant permissions** and **does not authorize any Council run**. Before any conclusion or action, consult canonical code/docs (`agent/README.md`, `agent/docs/*`, `src/fabric.ts`, `bridge.py`, `soval.py`). **Code and canonical docs win on conflict — report conflicts.** No evidence → no `VERIFIED`.

## 1. Purpose & ownership
LLM Council is a **multi-perspective deliberation capability owned by the Internal AGENT** (advises; does not decide, does not gain unrestricted authority). It structures how several independent LLM viewpoints are collected, challenged, and synthesized into an evidence-linked advisory report for the owner. It is **not** a new/competing agent, not a runtime, not an auto-dispatch orchestrator, not a Fabric/BLACKBOX verifier replacement, and **not** an approval/Gate-5 authority. **Owner authorizes and decides.**

## 2. Level-1 scope (this phase)
- Authorized (on explicit owner execution approval): create/maintain this doc and `LLM_COUNCIL_REPORT_TEMPLATE.md` under `agent/docs/`; manual, human-driven LLM deliberation as a **Level-1, read-only** activity producing drafted advisory findings (all model calls performed **manually by the owner/operator** — no automation).
- Forbidden: runtime, registration engine, trigger engine, Fabric/agent dispatch, provisioning, UP-U2 impl, Aimove changes, Docker operations, git commit/push, protected-source edits, service/package/migration/sync actions, **any actual Council run without separate explicit approval**.

## 3. Trigger guidance (design reference; no engine in L1)
- **Mandatory:** “Run a council”, “Convene the LLM Council”, “Get second/third opinions”, “Red-team this”, “Council review this”.
- **Strong:** “What would another model say?”, “Challenge this conclusion”, “Have the models deliberate”.
- **Non-trigger:** plain code edits or informational Q&A ⇒ **no Council mission invoked**. Missing Question/Alternatives/Decision-criteria ⇒ stop and ask.

## 4. Lifecycle mapping (closed set — B3-3)
Council deliberation phases are **internal analysis phases** and **MUST NOT** create new mission states. Closed mission lifecycle (`MISSION_LIFECYCLE.md` §2): `PROMPT_READY, AWAITING_APPROVAL, DISPATCHED, ACKNOWLEDGED, RUNNING, COMPLETED, VERIFIED, FAILED, REJECTED, CANCELLED, MANUALLY_DISPATCHED`. Undefined states (e.g. `COUNCIL_IN_SESSION`) are **illegal**. `COMPLETED != VERIFIED`. No auto-approval on timeout.

| Council phase | Mission state mapping | L1 meaning | Dispatch |
|---|---|---|---|
| INTAKE / QUESTION_FRAMING | pre-mission intake (or `REJECTED` if non-applicable) | frame the decision question, alternatives, criteria | no |
| CONTEXT_PACKAGING / SOURCE_VALIDATION | `PROMPT_READY` (→ `AWAITING_APPROVAL` only if Level≥2/sensitive dispatch, N/A in L1) | build shared context pack from canonical sources; label `VERIFIED_CONTEXT/INFERRED_CONTEXT/UNVERIFIED_CONTEXT`; no secrets in prompts | no |
| INDEPENDENT_LLM_INPUTS | **L1 = manual only.** Future: `DISPATCHED/MANUALLY_DISPATCHED → ACKNOWLEDGED → RUNNING` per verified adapter | each viewpoint obtained manually and **attributed to its source model**; never fabricate model outputs; missing model ⇒ explicit gap | **no (L1)** |
| CHALLENGE_ROUND (cross-examination) | `RUNNING` | each input challenged by at least one other viewpoint; disagreements preserved, not averaged away | no |
| EVIDENCE_VALIDATION / SYNTHESIZING | `RUNNING` → `COMPLETED` | validate claims against canonical sources; classify `VERIFIED/UNVERIFIED`; synthesize verified edges vs hypotheses | no |
| REPORT_GENERATED | `COMPLETED` (SELF_REPORTED until independently checked) | produce advisory report+transcript; no secrets | no |
| OWNER_REVIEW / DELIVERED | `COMPLETED` → `VERIFIED` only with independent evidence; else not VERIFIED | owner decides; Council advises only; no production action | no |

Illegal: any transition outside `MISSION_LIFECYCLE.md` §2, auto-approval, `VERIFIED` without evidence, any `DISPATCHED` without verified/confirmed delivery, **model output treated as authority**.

## 5. Evidence & claim classification
- **Claim classes:** `VERIFIED | PARTIAL | UNVERIFIED | REJECTED` (and `SELF_REPORTED/PARTIALLY_VERIFIED/CONTRADICTED` per `INDEPENDENT_VERIFICATION.md`). Missing evidence ⇒ not VERIFIED. Consensus among models is **opinion, not evidence**; a confident answer without a source is `UNVERIFIED`.
- **Attribution rule:** every Council input records model identity/source as *self-reported or operator-recorded* (`SELF_REPORTED` unless independently logged); unattributable inputs ⇒ `REJECTED`.
- **Integrity checks (when applicable):** identity, task linkage, mandate, payload/evidence refs, HMAC/signature *as implemented* (HMAC **alone** ≠ content or authorization proof), message/nonce/expiry/lease where they actually exist.
- **Context labels:** `VERIFIED_CONTEXT | INFERRED_CONTEXT | UNVERIFIED_CONTEXT`. No critical conclusion from unverified context alone.
- **Redaction:** prompts/reports never contain secrets/tokens/credentials/connection data (see §10).

## 6. Docker connection provenance (separated states)
AIMove may provide connection data, but states are **distinct and evidenced independently** (no secrets/tokens in reports; safe fingerprints only):
1. `CONNECTION_DATA_PROVIDED` → 2. `CONNECTION_DATA_CONSUMED` → 3. `DOCKER_ENDPOINT_REACHED` → 4. `DOCKER_ENGINE_IDENTIFIED` → 5. `CONTAINER_IDENTIFIED` → 6. `CONTAINER_STATE_VERIFIED` → 7. `APPLICATION_HEALTH_VERIFIED`.
**Rule:** never advance a state without evidence. Knowing an endpoint ≠ connectivity/success. Level 1 performs **no Docker operations**.

## 7. Fabric/B4 constraints (current verified facts — L1 dispatch forbidden)
- Fabric binds **`127.0.0.1` only** (`/root/projects/Aimove/src/fabric.ts:658`, loopback). Not a network-exposure finding, but **local surfaces exist**.
- `POST /tasks` accepts `kind:"sh"` commands (≤8000 chars) **with no auth** → local command-exec surface via workers. `POST /provision` HMAC is **verify-if-present / failure-open** when absent. `POST /notify` unauthenticated. CSRF/local browser drive-by is a risk on-device.
- **L1 rule:** LLM Council **MUST NOT dispatch** to Fabric or agents to obtain viewpoints. No `DISPATCHED` claims. If a model call is ever relayed through a channel, use `MANUALLY_DISPATCHED` semantics **only with explicit owner confirmation**; never fabricate ACK/dispatch/model output. Any future automated Council dispatch requires owner-approved B4 hardening (mandatory HMAC/nonce/expiry or strict allowlisted templates) + a verified adapter — **separate authorized mission**, outside protected sources.

## 8. Deliberation integrity (bounded independence)
- Viewpoints are **advisory only**: they cannot grant permissions, approve owner actions, or open Gate 5.
- **No manufactured consensus:** the synthesizer must preserve dissent; synthesis distinguishes `agreement backed by evidence` from `agreement without evidence`.
- **Independence is bounded** when any participant shares the same host/fabric trust domain (B4 applies) — reports must state this; cross-model review does not create an independent verifier (Guardian remains the bounded security reviewer, `SECURITY_ACCEPTED|SECURITY_PARTIAL|SECURITY_REJECTED`).

## 9. Failure/risk recording (design reference)
Per scenario: `failure_id, description, root_cause, assumption, evidence, likelihood(1-5 assessed), impact(1-5), detectability(1-5), earliest_signal, affected_component, risk_domain, mitigation, residual_risk`. Distinguish **most likely / most dangerous / critical SPOF / hidden assumption / cascading**. Ratings are **assessed relative signals, not calibrated probabilities**. Dependency-graph edges marked **verified** vs **hypothesis**. Recommendations are non-executing and classified `DOCUMENTATION_ONLY|TEST_REQUIRED|CODE_CHANGE_REQUIRED|ARCHITECTURAL_CHANGE_REQUIRED|OWNER_DECISION_REQUIRED` with required evidence/acceptance/regression/auth/rollback.

## 10. Output & redaction (governed)
- L1 artifacts: this spec + `LLM_COUNCIL_REPORT_TEMPLATE.md`. Any future filled report/transcript: `llm-council-report-[timestamp].html` / `llm-council-transcript-[timestamp].md` in an **owner-approved authorized path** (recommended governed location; `agent/workspace/reports/` only with explicit owner approval) — never in protected source dirs, never containing secrets/tokens/connection credentials.
- Reports must state: actual participants (models) + exclusions+reasons, timeouts/failures, available/missing evidence, timestamp, `HEAD`, git working-tree state.

## 11. Acceptance criteria (Level 1)
See preflight **AT-C1-01…08**: create-only under `agent/docs/` (no overwrites, 3 pre-existing mods untouched, **`HEAD=6143350` preserved**), closed-set lifecycle mapping with no undefined states and `COMPLETED!=VERIFIED`, explicit no-dispatch + B4 facts, attribution/consensus-is-not-evidence rules, 7-state Docker provenance, complete evidence classes + HMAC-alone rejected, Gate/Guardian/owner boundaries + **registration≠permission**, template covers full schema, README registration lists both capabilities. **No runtime/dispatch tests and no actual Council run** (out of scope L1).

## 12. Regression risks & open items
- Risk: doc read as authority/permission, as enabling runtime, or as auto-dispatching models — mitigated by banners/AT-C1-06/AT-C1-03.
- Risk: model consensus mistaken for verification — mitigated by §5 attribution rule and template §7.
- Open (blockers to runtime, tracked): UP-U2→U4→U5→U6 substrate, B4 hardening + verified adapter, model-channel authorization, owner-approved report path, explicit per-phase implementation authorization. **No item here authorizes execution.**
