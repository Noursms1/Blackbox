# MISSION_AUDIT_AND_FAILURES

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Audit: reuse before inventing

The existing hash-chained append-only AuditLog (`agent/registry.py`) is the right
backbone: every entry `{ts, actor, action, payload, prev, hash}` with secret
redaction applied (password/token/secret/otp/api_key). Mission records become a
payload family on this chain — no second audit mechanism.

Known pre-existing integrity note (honest reporting): the *sovereign-level* audit
chain (`/root/sovereign/audit/audit.jsonl`, separate file) has a **pre-existing
record-410 verification break**, repairable only by history rewrite — not attempted
here (append-only rule; awaiting explicit owner corrective authorization). The
agent-level chain in `agent/data/` is fresh and empty today.

## 2. Mission Record Schema (appended, one per event)

```
{mission_id, parent_mission_id, sender, recipient, project_id,
 prompt_hash, prompt_version, authorization_decision,
 dispatch_ts, ack_ref, execution_evidence[], verification_outcome,
 owner_approval_ref, disposition}
```

No tokens/credentials in any field (redaction + writer-side refusal).

## 3. Failure Families (mission §12)

| Family | Examples | Auto handling | Escalation |
|---|---|---|---|
| unavailable | recipient down (NEXUS :8000 refused), fabric cold | mark subtask PAUSED, evidence kept | owner when blocking mission |
| transport | channel error, hash mismatch on receipt | retry ≤2, else FAILED | owner |
| auth | invalid credentials, unauthorized op | REJECTED + record | owner always |
| dependency | missing dependency, import/tool absent | PAUSED for provision | owner |
| timeout | lease/timeout expiry | FAILED (retryable if idempotent) | owner after max |
| repeats | repeated failures of same family | auto-retry suspended | owner |
| conflict | conflicting modifications, duplicate tasks | quarantine evidence | owner arbitration |
| quality | failed tests, unexpected source changes, unverified completion | CONTRADICTED/SELF_REPORTED flags | owner |
| integrity | circular delegation, resource exhaustion | mission aborted, chain entry | owner |

## 4. FailureManager (proposed)

```python
class FailureManager:
    def record(self, subtask, family, evidence) -> None        # always
    def retry_safe(self, subtask) -> bool                      # idempotency + evidence check
    def recommend(self, subtask) -> RecoveryPlan               # concrete recovery steps
    def escalate(self, subtask, reason) -> EscalationRecord    # owner-visible
```

Rules: preserve evidence before any reaction; never repeat destructive operations on
retry; responsible participant identified from envelope + lease, not assumed.

## 5. Traceability test for the whole design

Given any final report, one must be able to reconstruct: who was asked, exactly what
prompt (hash/version), who approved what, what was delivered (channel + ts), what
was acknowledged, what was executed, what was verified — purely from the chain.
