# LLM COUNCIL REPORT TEMPLATE — Manual / Level 1

> **Non-authoritative template.** Level 1 = manual, read-only deliberation; **no Fabric/agent dispatch, no runtime, no Gate 5 action, no model output as authority**. Every claim carries evidence + verdict. `COMPLETED != VERIFIED`. Consensus ≠ evidence. Never include secrets/tokens/credentials. Code/canonical docs win on conflict.

## Companion artifact
- Transcript: `llm-council-transcript-[YYYYMMDDThhmmssZ].md` (chronological steps, prompts used, sources consulted [paths/commands], per-viewpoint attributions, decisions, observations vs inferences labeled).

---
## 1. Header
- **report_id:** `llm-council-report-[timestamp]`
- **mission_id / request:** 
- **timestamp_utc:** 
- **facilitator (human):** 
- **baseline_head:** `6143350` (verify at run time) | actual: 
- **git_working_tree:** (summary; note pre-existing modified/untracked files)
- **gate_5:** CLOSED
- **authorization_level/scope:** Level 1, read-only/manual, dispatch=FORBIDDEN
- **overall_verdict (advisory only):** (and confidence limits)

## 2. Executive Summary
- Decision question (one line):
- Council recommendation (advisory):
- Most likely failure of the plan:
- Most dangerous failure:
- Critical single point of failure:
- Key hidden assumptions:
- What is verified vs unverified (honest):

## 3. Mission Context
- **Trigger:** (mandatory/strong/none) — exact phrase:
- **Question under deliberation:**
- **Alternatives considered:**
- **Decision criteria:**
- **Scope in / out:**
- **Context pack:** (each item labeled `VERIFIED_CONTEXT | INFERRED_CONTEXT | UNVERIFIED_CONTEXT`, with source; secrets excluded)

## 4. Verified Project Baseline
| Item | Source (path/command) | Result | Evidence/hash | Verdict |
|---|---|---|---|---|

## 5. Council Viewpoint Matrix (per viewpoint — attribution required, no inference)
| # | Viewpoint source (model/channel, as recorded) | Attribution class | Prompt/context pack ref | Key claims | Claims with sources | Limitations/biases stated | Participated? | Exclusion reason |
|---|---|---|---|---|---|---|---|---|
> Attribution class: `OPERATOR_LOGGED | SELF_REPORTED | UNATTRIBUTED(⇒REJECTED)`. Missing model ⇒ explicit gap; never fabricate a viewpoint. Consensus is opinion, not evidence.

## 6. Challenge Round (cross-examination)
| Viewpoint challenged | Challenger | Challenge raised | Response | Resolved? | Residual disagreement |
|---|---|---|---|---|---|
> Dissent must be preserved — do not average disagreements away.

## 7. Evidence Validation Results
| Item/claim | Source/producer (model or canonical doc) | Linkage (task/mandate/ref) | Integrity checks (identity, evidence ref, HMAC-not-alone, etc.) | Verdict | Notes |
|---|---|---|---|---|---|
> Unattributed/unlinked ⇒ `REJECTED` or untrusted; excluded from verified conclusions. Model confidence without source = `UNVERIFIED`.

## 8. Guardian Review (bounded independence)
- **verdict:** `SECURITY_ACCEPTED | SECURITY_PARTIAL | SECURITY_REJECTED`
- **reviewed:** auth gaps, identity confusion, credential/secret exposure, isolation/trust boundaries, Gate bypass risk, provisioning≠installation, registration≠runtime, connection-data≠connectivity, Gate 5 preserved.
- **findings:**
- **independence limit:** Guardian is a fabric worker (same host/fabric trust domain; B4) — **cannot** grant permissions/approve/open Gate 5. Council viewpoints are advisory only. Owner + guards + independent evidence remain authoritative.

## 9. Failure Dependency Graph
- **Nodes:** (failures/components)
- **Edges:** `A -> B` because … [**verified relationship** | **hypothesis** + basis]
- Highlights: cascading failures, hidden dependencies, SPOFs, recovery/trust-boundary gaps.

## 10. Synthesis (dissent preserved)
- Agreement backed by evidence:
- Agreement without evidence (labeled `UNVERIFIED`):
- Unresolved dissent (kept as-is):
- Most likely failure / most dangerous failure / SPOFs:

## 11. Revised Plan (recommendations only — no execution)
| risk_id | proposed_change | technical_reason | required_evidence | acceptance_criteria | regression_tests | dependencies | required_authorization | rollback | class |
|---|---|---|---|---|---|---|---|---|---|
> class: `DOCUMENTATION_ONLY|TEST_REQUIRED|CODE_CHANGE_REQUIRED|ARCHITECTURAL_CHANGE_REQUIRED|OWNER_DECISION_REQUIRED`. Recommendations, not orders.

## 12. Pre-Execution Checklist
- [ ] Baseline verified (HEAD/status) and preserved
- [ ] Canonical docs/code consulted; conflicts reported
- [ ] Every viewpoint attributed; no fabricated model output
- [ ] Evidence gathered per claim; consensus not treated as evidence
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
- (explicit owner decisions/approvals needed; none implied — including any actual Council run)

---
*End of template. Lifecycle mapping & constraints: see `LLM_COUNCIL_CAPABILITY.md` and `MISSION_LIFECYCLE.md` (closed set).*
