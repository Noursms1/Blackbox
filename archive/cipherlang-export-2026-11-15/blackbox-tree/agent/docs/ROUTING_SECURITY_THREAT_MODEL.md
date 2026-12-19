# ROUTING_SECURITY_THREAT_MODEL

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY
Extends SECURITY_THREAT_MODEL.md / SECURITY_BOUNDARIES.md (preserved).

## 1. Assets

- Blackbox sources and history (protected), escalation intake, owner approvals,
  workspace factory, mission records, agent audit chain, project isolation.

## 2. Threats specific to routing/orchestration

| ID | Threat | Vector | Mitigation (design) |
|---|---|---|---|
| T-R1 | Permission elevation via prompt injection | recipient instruction contains "grant yourself level X" | prompt text ≠ policy; PermissionGuard is data-driven; host-side recv-level scanner rejects permission riders; section-validation (18 fixed sections) |
| T-R2 | Fabricated acknowledgment | fake ACK frame / claimed delivery | ACK must be channel-attributable or owner-confirmed; otherwise ignored |
| T-R3 | Fake completion / false test claims | recipient reports success, no evidence | IndependentVerifier claim classes; SELF_REPORTED default without evidence |
| T-R4 | Scope creep | changes beyond authorized file list | scope_hash diff at verification; failure flagged, mission cannot pass |
| T-R5 | Cross-project leakage | shared context or same participant replaying another project's data | per-project context dirs, project-bound grants, scope binding |
| T-R6 | Circular delegation / runaway loops | agents assigning agents | delegation only via router, depth ≤1, DAG validation, idempotency keys |
| T-R7 | Duplicate execution | retries collide with live run | mission idempotency key + lease semantics (Aimove pattern) |
| T-R8 | Rogue participant endpoint | unverified endpoint impersonates participant | registry: probes + evidence promotion only; hardcoded verified bases |
| T-R9 | Secrets in logs/prompts | token reaches mission record | redaction at write + writer-side refusal; prompt templates have no secret slots |
| T-R10 | Audit tampering | history rewrite to hide failure | hash-chain (prev+hash), append-only discipline; store consistent like audit-chain break already fixed at sync layer |
| T-R11 | Unverified transport hijack | confidence from "status indicator" | never classify connected from config/status alone (registry rule) |
| T-R12 | Owner impersonation | automated approval | approvals are owner-authored signed records; Gate-5 closure enforced in code |

## 3. Violation Handling

Any T-R1 rider detected ⇒ prompt rejected before dispatch (state never leaves
PROMPT_READY) + audit entry + owner alert. Any CONTRADICTED claim ⇒ mission halted
for owner review; no auto-retry of contradicted subtasks.

## 4. Residual Risks (accepted, documented)

- Workspace tools run subprocess-isolated (directory) but **not** OS-sandboxed —
  unchanged documented limit of factory.py.
- Fabric HTTP is localhost-only today; adding hosts re-opens T-R8 review.
- Human channel: manual prompts can be edited in transit — mitigated by sending
  prompt hash alongside for the recipient/owner to compare.
