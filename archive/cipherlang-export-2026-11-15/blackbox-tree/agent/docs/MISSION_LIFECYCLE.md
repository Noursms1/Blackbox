# MISSION_LIFECYCLE

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Why states matter

Prompt generation, dispatch, acknowledgment, execution, completion and verification
are six different facts. Collapsing them is how fake success is manufactured. The
lifecycle makes collapsing impossible.

## 2. Mission States (closed set)

```
PROMPT_READY        prompt generated (hash recorded), not sent
AWAITING_APPROVAL   permission policy requires owner approval; no transport action
DISPATCHED          transport layer confirmed delivery of the message
ACKNOWLEDGED        recipient confirmed receipt (frame or owner confirmation)
RUNNING             actual execution confirmed (progress/frame/artifact)
COMPLETED           recipient reported completion  (SELF_REPORTED)
VERIFIED            independent evidence confirms the required result
FAILED              execution failed (with failure family, evidence preserved)
REJECTED            recipient or authorization system refused the task
CANCELLED           owner cancelled (allowed unless Level-4 commit phase started)
MANUALLY_DISPATCHED owner-confirmed manual delivery of an exported prompt
```

**Closed vocabulary (B3-3):** states outside this set are **illegal** and must be
rejected (e.g. `PENDING_RELEASE_MEMO` is undefined — the release path is
`AWAITING_APPROVAL` with a Level-4 owner approval record; never a free-form memo state).

**Allowed transitions (enforced):**
`PROMPT_READY → {AWAITING_APPROVAL, DISPATCHED, MANUALLY_DISPATCHED, REJECTED, CANCELLED}`;
`AWAITING_APPROVAL → {DISPATCHED, MANUALLY_DISPATCHED, REJECTED, CANCELLED}` (no auto-expiry into approval);
`DISPATCHED → {ACKNOWLEDGED, RUNNING, FAILED, REJECTED, CANCELLED}`;
`MANUALLY_DISPATCHED → {ACKNOWLEDGED, RUNNING, FAILED, REJECTED, CANCELLED}`;
`ACKNOWLEDGED → {RUNNING, FAILED, REJECTED, CANCELLED}`;
`RUNNING → {COMPLETED, FAILED, REJECTED, CANCELLED}`;
`COMPLETED → {VERIFIED, FAILED}` (VERIFIED only via IndependentVerifier verdict);
terminal: `VERIFIED, FAILED, REJECTED, CANCELLED`. Any other transition ⇒ `ILLEGAL_TRANSITION` + audit + halt.

Illegal transitions (enforced, not conventional):
- `PROMPT_READY → DISPATCHED` without an adapter `deliver()`/owner confirmation.
- `→ COMPLETED` from anything other than a recipient report.
- `COMPLETED → VERIFIED` without an IndependentVerifier verdict record.
- `AWAITING_APPROVAL → (auto-transition)` on timeout. Approval never expires into approval.

## 3. Subtask propagation

Parent mission state is computed from subtask states — parent `VERIFIED` only when
all subtasks earn VERIFIED (or owner explicitly accepts a declared partial, recorded).

## 4. Regeneration & cancellation

- Owner edits → new prompt version (old retained), state resets to PROMPT_READY.
- Cancel valid for missions not in a Level-4 commit phase; cancellation is audited.

## 5. Persistence

Mission state machine transitions append to `agent/data/missions/<id>/state.jsonl`
+ audit chain entry per transition (timestamps, actor, evidence pointer).
State resets never delete history; corrections are new appended records.
