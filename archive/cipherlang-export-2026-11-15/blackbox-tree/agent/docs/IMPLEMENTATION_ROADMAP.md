# IMPLEMENTATION_ROADMAP
P0 forensic (this) -> P1 owner identity -> P2 visitor/phone -> P3 factory -> P4 coordination hardening -> P5 observability -> P6 prod readiness
Each step: HEAD verify, patch, test, evidence. Gate5 closed till owner authorizes.

---

## PROPOSED EXTENSION — Mission AGENT-UNIVERSAL-DIRECTION-001 (2026-11-09)
*Change proposal recorded in mission final report: original roadmap preserved above;
extension appended (not overwriting). Ownership/sequencing to be decided by owner.*

UP-U1 Universal direction layer design docs (this mission) — DONE (15 design docs in agent/docs/)
UP-U2 ParticipantRegistry + CapabilityAnalyzer implementation (read-only probes; NEXUS probe, no services)
UP-U3 PromptEngine + templates + section validation (export for manual channels)
UP-U4 MissionRegistry on existing hash-chained AuditLog; lifecycle state machine (closed transitions per MISSION_LIFECYCLE.md §2)
UP-U5 PermissionGuard (levels 0–4; Gate-5 closure enforced in code)
UP-U6 CommunicationAdapters: fabric HTTP + escalation intake + manual export (verified only)
UP-U7 CommandRouter + MissionPlanner (DAG, idempotency, retries≤2)
UP-U8 ExecutionTracker + ResultCollector + IndependentVerifier (claim classes)
UP-U9 FailureManager + mission audit records (families from MISSION_AUDIT_AND_FAILURES.md)
UP-U10 OwnerCommandCenter (CLI-first); warrant merge point into P1 owner identity
UP-U11 Acceptance suite per ACCEPTANCE_TEST_SPECIFICATION.md (22 families, P+N)
UP-U12 Owner-gated integration phase (Level 3) — requires explicit owner authorization

Sequencing (B3-4, strict total order): `U2 → U3 → U4 → U5 → U6 → U7 → U8 → U9 → U10 → U11 → U12`. **U4 MUST close before U5** (PermissionGuard consumes approval records/state from MissionRegistry). No phase depending on U4 may start while U4 is open.
No phase touches protected sources until Level-3 mission separately authorized.
Baseline rule inherited: verify HEAD before any operation.
