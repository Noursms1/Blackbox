# MULTI_AGENT_ORCHESTRATION

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Purpose

Coordinate several participants on one objective, with explicit dependencies and
per-task accountability, while preventing the classic failure modes:
infinite loops, duplicate execution, uncontrolled agent-to-agent delegation.

## 2. Work Breakdown

Every coordinated mission decomposes into subtasks:

```
SubTask = {
  parent_mission_id, subtask_id, participant (assigned), required_inputs[],
  expected_outputs[], depends_on[], permission_scope, timeout, completion_criteria,
  retry_policy: {max_attempts: 2}, state: <mission-lifecycle state>
}
```

Example (owner: "build a new secure application and prepare it for release"):

| # | Participant | Subtask |
|---|---|---|
| 1 | Sovereign | coordination of the mission |
| 2 | Factory Agent | create the independent application (workspace-isolated, Level 2) |
| 3 | NEXUS | application generation — **only if verified; today OFFLINE ⇒ deferred** |
| 4 | AIMOVE | execute authorized agent tasks (e.g. build/test tags) |
| 5 | (capability tag: `security-review`) | inspect security boundaries — offered by `guardian` only after guardian's escalation-consumer path is verified with evidence; until then map to read-only Internal AGENT analysis or owner-approved human review (not a registered standalone participant) |
| 6 | (capability tag: `test-execution`) | execute the test plan — offered by any agent with proven test-execution capability (currently `builder`/`fahs-worker` pending CapabilityAnalyzer proof); not a registered standalone participant |
| 7 | Internal AGENT | monitor + independent evidence evaluation |
| 8 | Owner | approve final release (never delegated) |

**Registration rule (B3-1):** "Security Reviewer" and "Testing Agent" are capability roles, **not** registered participants. They must not appear in PARTICIPANT_REGISTRY until identity + capability evidence exists (registry §6: no classification without evidence; PAIRING rule). They may be mapped to verified participants (e.g. `guardian`/`builder`) only when equivalence is proven per capability tag.

Each participant receives its own tailored prompt (PromptEngine), never a copy of
another participant's prompt with fragments that it cannot honor.

## 3. Dependency Model

- DAG only. `depends_on` is validated to be acyclic at plan time (topological sort
  must succeed, otherwise mission rejected: `PLAN_INVALID_CYCLIC`).
- A subtask starts only when all dependencies reach `VERIFIED` (not merely
  COMPLETED — unless the plan explicitly declares `accept_partial` and owner approved).
- Timeout expiry: subtask → FAILED, evidence preserved, FailureManager evaluates
  retry-safety; second failure escalates to owner.

## 4. Loop & Duplication Prevention

- **Delegation depth**: a participant may delegate only through the router (it
  cannot assign subtasks itself); max depth 1 by default. Agent-to-agent direct
  mission grants are unauthorized.
- **Idempotency key**: `{project_id, parent_mission_id, subtask_signature_hash}`,
  checked in MissionRegistry before dispatch → duplicate submission rejected.
- **Loop containment**: no retry storm (max 2 attempts), no re-dispatch of a
  VERIFIED subtask, lease semantics for tracked executions (mirroring Aimove's
  leaseUntil sweep) so crashed transports do not double-run tasks.

## 5. Failure Semantics

- Recipient unavailable / channel failure → subtask PAUSED with evidence, not
  silently reassigned; reassignment requires owner approval for Level≥2.
- Conflicting modifications (two participants touching same artifact) →
  conflicting-modifications failure family (MISSION_AUDIT_AND_FAILURES.md §3);
  resolution: owner arbitration, not automatic merge.

## 6. Orchestration Record

Full DAG, per-subtask states, artifacts and verdicts are persisted under
`agent/data/missions/<mission_id>/` and counted in the audit chain, enabling the
final owner report to state exactly: what was verified, what is self-reported,
what was never attempted.
