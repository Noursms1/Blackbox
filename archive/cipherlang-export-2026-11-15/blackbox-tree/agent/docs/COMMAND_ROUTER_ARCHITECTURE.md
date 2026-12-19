# COMMAND_ROUTER_ARCHITECTURE

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY (implementation explicitly NOT authorized in this mission)

## 1. Purpose

Translate an owner request into an executable mission specification, route it to the
best-suited verified participant, supervise execution, and close the loop with an
independently verified report.

## 2. The Router Pipeline (per mission)

```
OWNER REQUEST
 → REQUEST UNDERSTANDING      (extract objective, constraints, project, risk)
 → PROJECT CONTEXT RETRIEVAL  (ContextResolver; per-project isolation)
 → PARTICIPANT DISCOVERY      (ParticipantRegistry.probe())
 → CAPABILITY MATCHING        (required_caps ⊆ verified caps; OFFLINE ⇒ hard block)
 → MISSION PLANNING           (tasks, deps, timeouts; multi-agent if needed)
 → PROMPT GENERATION          (PromptEngine; 18 sections; hash recorded)
 → PERMISSION VALIDATION      (PermissionGuard; request level ≤ authorized level)
 → OWNER APPROVAL (when required: Level ≥2, or any new external dispatch)
 → AUTHORIZED DISPATCH        (CommunicationAdapters only — verified transports)
 → EXECUTION TRACKING         (ExecutionTracker; states never collapsed)
 → RESULT COLLECTION          (ResultCollector; artifacts + hashes)
 → INDEPENDENT VERIFICATION   (IndependentVerifier; claim classes)
 → FINAL OWNER REPORT
```

## 3. Selection Rule

`pick(capability set)` returns the idle participant whose **verified** capabilities
cover all required tags; ties broken by (a) most specific capability set,
(b) lowest recent failure rate; records reason string in the plan for auditability.
No arbitrary priority, no hardcoded participant-name preference.
Mirror of Aimove `pickAgent()` semantics, adapted to registry evidence.

## 4. Module Design

Proposed: `agent/router/` package, all stores under `agent/data/`.

```
router/command_router.py   CommandRouter.route(request) -> MissionPlan
router/permission.py       PermissionGuard.authorize(mission, participant) -> GRANT/DENY
router/planner.py          MissionPlanner.plan(mission) -> task DAG
tracker.py (reuse!)        TaskRegistry for mission/subtask status
```

- Responsibility mapping (§14 of mission brief) is logical, not a demand for
  duplicate implementations: TaskRegistry/AuditLog from `agent/registry.py` are
  reused for MissionRegistry/AuditManager duties; ProjectMonitor reused by
  IndependentVerifier for baseline checks.

## 5. Hard Gates

- Any mission at Level 2+ or involving an unverified channel stops at
  AWAITING_APPROVAL with a complete plan + risk summary. No timeout auto-approves.
- Router refuses to route a task to a participant classified OFFLINE/UNVERIFIED
  (mission fails with `NO_VERIFIED_RECIPIENT` rather than falling back silently).
- Router does not implement infinite retries: max attempts=2 per subtask, then
  escalation to owner (FailureManager).

## 6. determinism & Replay

Missions are reproducible: plan + participant snapshots + prompt hashes persisted;
re-running verification on the same artifacts must yield the same verdict class.

## 7. Out of Scope in This Mission

No code is written. This document is the implementable specification; any
implementation is a new mission requiring owner authorization (Gate 5 stays CLOSED).
