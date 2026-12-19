# PROMPT_ENGINE_ARCHITECTURE

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Purpose

Generate a complete, professional prompt **tailored to each recipient's verified
role, capabilities and restrictions** — never one generic template for all.

A prompt is *content*. It grants nothing. Permissions are enforced independently
(PermissionGuard). A prompt containing an instruction to elevate permissions must be
rejected by construction (see ROUTING_SECURITY_THREAT_MODEL.md §3).

## 2. Recipient Profiles

Prompts are generated from the participant profile (PARTICIPANT_REGISTRY.md), so the
rendered content depends on what the recipient can actually do:

| Recipient | Prompt orientation |
|---|---|
| BLACKBOX | source analysis, architecture, security, tests; read-only rules |
| NEXUS | application generation, build, packaging (only when verified — today OFFLINE ⇒ no prompt dispatch, block mission) |
| AIMOVE | agent-task submission matching verified fabric capabilities/tags |
| Sovereign | discovery, orchestration, task allocation over fabric API |
| Bridge | connectivity, transport, sync, hash verification |
| Factory Agent | independent tools/apps/scripts inside `agent/workspace/` |
| Human developer | full engineering assignment: scope, files, deliverables, restrictions, acceptance criteria |
| External AI | not generated today (UNVERIFIED participant) |

## 3. The 18 Mandatory Sections

Every generated prompt must include and mark (machine-checkable):

1. Mission ID   2. Recipient identity   3. Sender identity   4. Project context
5. Mission objective   6. Technical background   7. Current verified state
8. Exact requested tasks   9. Expected deliverables   10. Permitted operations
11. Prohibited operations   12. File/directory boundaries   13. Security requirements
14. Testing requirements   15. Evidence requirements   16. Acceptance criteria
17. Reporting format   18. Escalation conditions

A prompt missing any section is invalid: `PROMPT_INVALID` state, not dispatchable.

## 4. Module Design

Proposed: `agent/prompts/engine.py`

```python
class PromptEngine:
    def generate(self, mission: MissionSpec, recipient: ParticipantRecord) -> Prompt
    # Prompt = {mission_id, recipient, sender, rendered_text, sha256, version, sections: list[str]}
    def validate(self, prompt: Prompt) -> list[str]   # missing/invalid section ids
    def export_text(self, prompt: Prompt) -> str      # human-readable export for manual dispatch
```

- Templates per recipient-class stored under `agent/prompts/templates/` with
  section-slot placeholders; context fills slots from ContextResolver only.
- Every generated prompt is hash-chained into the mission audit record (prompt hash
  + version). Editing by the owner produces a new version, old version retained.
- No secrets are ever interpolated into a prompt: ContextResolver supplies project
  context only (MISSION_CONTEXT_MANAGEMENT.md §5).

## 5. Quality Rules for Generated Prompts

- No guessing: every requirement stated explicitly (files, tests, evidence).
- Boundaries stated as absolute paths, not vague "project files".
- Evidence requirements require machine-verifiable artifacts (test output,
  git head/diff, file hashes) — matching INDEPENDENT_VERIFICATION.md.
- "If you cannot complete X, fail early and report" clause mandatory.
- For recipients without automated channels: export_text only; dispatch stays
  `MANUALLY_DISPATCHED` until owner confirms delivery. No fabricated ACK.

## 6. Acceptance Tests for This Module (design targets)

Positive: generation for each verified participant yields all 18 sections; export
round-trips; hash stable across regeneration of identical input.
Negative: missing-section generation rejected; secret interpolation attempt
redacted+blocked; prompt for OFFLINE participant cannot enter DISPATCHED state.
