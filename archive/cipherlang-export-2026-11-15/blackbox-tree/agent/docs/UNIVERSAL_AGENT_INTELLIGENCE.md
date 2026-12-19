# UNIVERSAL_AGENT_INTELLIGENCE

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline verified: git HEAD `6143350` | Doc status: APPROVED-FOR-DESIGN (read-only mission)

## 1. Purpose

This document defines the evolution of the Internal AGENT (`agent/`) from a passive
read-only monitor into an intelligence and direction layer for the owner.

The Internal AGENT becomes the central intelligence for:

1. Knowing the architecture of the whole ecosystem.
2. Knowing each participant's real capabilities (not assumed ones).
3. Selecting the right participant per task.
4. Producing precise, context-aware prompts (PROMPT_ENGINE_ARCHITECTURE.md).
5. Routing owner requests into executable missions (COMMAND_ROUTER_ARCHITECTURE.md).
6. Coordinating multiple participants (MULTI_AGENT_ORCHESTRATION.md).
7. Verifying returned work independently (INDEPENDENT_VERIFICATION.md).
8. Reporting the true state — never manufactured success.

## 2. Non-Goals and Hard Boundaries

- The Internal AGENT **coordinates and supervises; it does not acquire unrestricted
  authority** over what it supervises.
- No replacement of working components: `monitor.py`, `registry.py`, `analyzer.py`,
  `factory.py` are preserved and reused as the foundation.
- Read-only toward protected BLACKBOX sources stays unchanged.
- Owner-controlled Factory Mode stays unchanged (`agent/workspace/` isolation).
- A prompt never grants permissions (mission 7); the PermissionGuard enforces policy
  independently of prompt text.
- The owner retains final authority on approval, dispatch, integration, release.

## 3. Existing Foundation (VERIFIED)

| Component | Evidence | Reuse role |
|---|---|---|
| `monitor.py` — ProjectMonitor (34 L) | git head/status/diff/untracked, read-only | change detection + baseline verification for every mission |
| `registry.py` — TaskRegistry + AuditLog (53 L) | hash-chained append-only audit (`agent/data/audit.jsonl`), secret redaction | mission records + audit backbone |
| `analyzer.py` (23 L) | sha256 hash-tree snapshot, duplicate-basename drift detection | independent evidence collection |
| `factory.py` (60 L) | `_safe_workspace()` traversal rejection, `_is_protected()` external-write block | Level-2 execution model reference |
| `tests/` (7 tests, 104 L) | executed 2026-11-09: **7/7 PASS**, git status unchanged | acceptance baselines stay green |

## 4. Intelligence Layers (new, design only)

```
L1  Participant Intelligence   -> PARTICIPANT_REGISTRY.md + CapabilityAnalyzer
L2  Context Intelligence       -> MISSION_CONTEXT_MANAGEMENT.md + ContextResolver
L3  Direction Intelligence     -> PromptEngine + MissionPlanner + CommandRouter
L4  Supervision Intelligence   -> ExecutionTracker + ResultCollector + IndependentVerifier
L5  Accountability Intelligence-> MissionRegistry + AuditManager + FailureManager
```

Each layer is a module with a narrow interface; no layer may bypass PermissionGuard.

## 5. Core Invariants (apply to every layer)

- I-1 `DISPATCHED != ACKNOWLEDGED != RUNNING != COMPLETED != VERIFIED` — never collapse states.
- I-2 No fabricated acknowledgment or result. Missing evidence ⇒ `SELF_REPORTED` or `UNVERIFIED`.
- I-3 No self-approval: the Internal AGENT never approves its own implementation.
- I-4 Manual channels must be recorded as `MANUALLY_DISPATCHED` only after owner confirmation.
- I-5 Every mission belongs to exactly one project id; cross-project data is isolated.
- I-6 Secrets never enter mission records (registry redaction reused).

## 6. Status Classification Vocabulary (mission-wide)

Participants: `VERIFIED_CONNECTED | CONNECTED_LIMITED | REGISTERED_ONLY | OFFLINE | UNVERIFIED | UNSUPPORTED`
Claims: `VERIFIED | SELF_REPORTED | PARTIALLY_VERIFIED | UNVERIFIED | CONTRADICTED`
Mission states (closed set): `PROMPT_READY, AWAITING_APPROVAL, DISPATCHED, ACKNOWLEDGED, RUNNING, COMPLETED, VERIFIED, FAILED, REJECTED, CANCELLED, MANUALLY_DISPATCHED` — undefined states (e.g. `PENDING_RELEASE_MEMO`) are illegal; see `MISSION_LIFECYCLE.md` §2 for the allowed transition table.

## 7. Current Ecosystem Verdicts (evidence-based, 2026-11-09)

| Participant | Verdict | Evidence |
|---|---|---|
| BLACKBOX | VERIFIED_CONNECTED | HEAD `6143350`, monitor/analyzer operational |
| Internal AGENT | VERIFIED_CONNECTED | own code inspected; 7/7 tests PASS |
| Factory Agent | VERIFIED_CONNECTED | `factory.py` isolation verified by test_no_protected_write/test_create_and_run |
| Sovereign (fabric) | VERIFIED_CONNECTED | `http://127.0.0.1:4747` up, 8 agents with declared mandates |
| AIMOVE | VERIFIED_CONNECTED | fabric runtime + CLI (`bin/aimove.mjs`) in use |
| Bridge | VERIFIED_CONNECTED | `bridge.py out` sync verified-total=39, hash-checked |
| NEXUS | OFFLINE | `/root/NEXUS-OUTPUT` exists but empty; `:8000/health` refused |
| Human Developers | UNVERIFIED | no identity/account system (design only: OWNER_IDENTITY_DESIGN.md) |
| External AI Agents | UNVERIFIED | no verified channel; none will be invented |
| Company Projects | REGISTERED_ONLY | concept + COMPANY_PROJECT_STORAGE.md; no runtime registry |

## 8. Acceptance for This Charter

The charter is satisfied only when a mission can be traced from owner request through
dispatch, execution, independent verification and final report **without any step
requiring trust in an unverified claim**, and the existing 7 agent tests remain green.
