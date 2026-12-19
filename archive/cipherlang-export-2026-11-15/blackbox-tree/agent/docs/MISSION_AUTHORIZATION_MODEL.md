# MISSION_AUTHORIZATION_MODEL

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Principle: authorization is independent of prompt text

A mission carries a permission policy as data. The recipient must enforce it
independently (prompt never grants). No participant can elevate its own level.

## 2. Execution Levels

### LEVEL 0 — PUBLIC READ
- Read approved public reports, permitted monitoring info.
- Writes: none. Corresponds to PUBLIC/MONITOR mode of the existing AGENT.

### LEVEL 1 — INTERNAL ANALYSIS
- Read protected project info within authorized scope; analyze architecture;
  generate reports; create proposed prompts.
- Writes only: `agent/data/`, `agent/docs/`.
- No source modification. (Current mission runs at exactly this level.)

### LEVEL 2 — OWNER FACTORY
- Create independent projects; modify files inside `agent/workspace/` only;
  run permitted tests/tools; produce independent builds.
- No unrestricted access to BLACKBOX. Evidence model: existing `factory.py`
  isolation (`_safe_workspace`, `_is_protected`, tool subprocess cwd isolation
  with documented non-OS-sandbox limit).

### LEVEL 3 — PROTECTED IMPLEMENTATION
- Modifies protected BLACKBOX sources. Requires **separate explicit owner
  authorization per applicable mission**. Each mission lists exact target files;
  anything outside the list is a violation, detected by IndependentVerifier diff.

### LEVEL 4 — PRODUCTION / DEPLOYMENT / SYNC
- Production changes, deployment, repository synchronization, release.
- Requires explicit owner authorization **and additional verification**
  (second evidence pass, Guardian/escalation flow e.g. windows-verification).

## 3. Module Design

```python
class PermissionGuard:
    def authorize(self, mission, participant) -> Decision
    # Decision = {GRANT, DENY(reason: level_exceeded | recipient_unauthorized |
    #                           project_mismatch | rider_removed | ...),
    #             granted_level, required_evidence}
```

Rules:
- `required_level(mission) ≤ granted_level(participant)` and
  `authorized_level ≤ owner_approval_record.level` — both must hold; else DENY.
- Owner approval is a signed record: `{mission_id, level, approved_at, scope_hash}`
  stored in the mission registry; unforgeable-by-design (append-only chain).
- Gate 5 (production gate) starts CLOSED; Level 4 authorization is impossible
  while closed — enforced in code, not by convention.

## 4. Cross-Cutting

- Project-boundary rule: participant is granted project-scoped scope only;
  multi-project missions need per-project sub-approvals.
- Re-run/escalation to next level = new authorization, not mutation of an old one.

## 5. Acceptance for this model

A test suite exercising: grants at each level, DENY on level exceedance,
DENY on project mismatch, approval record verification, and the enforcement of
Gate-5 closure.
