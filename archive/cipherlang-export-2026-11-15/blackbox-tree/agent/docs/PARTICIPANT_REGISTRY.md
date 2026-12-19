# PARTICIPANT_REGISTRY

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Purpose

Canonical registry of every participant available to the Internal AGENT, with
evidence-based classification. Configuration alone, registration alone, or a
displayed status indicator **never** counts as connection evidence.

## 2. Module Design

Proposed module: `agent/participants/registry.py` (new responsibility layer; reuses
`agent.data` storage conventions — no external database).

```python
class ParticipantRecord(TypedDict):
    name: str                 # unique id, e.g. "sovereign-fabric"
    responsibility: str
    location: str             # path or URL actually observed
    project_association: list[str]   # project ids
    languages: list[str]
    capabilities: list[str]   # verified capability tags
    interfaces: list[str]     # e.g. "http:4747", "fs:/root/sovereign"
    auth: str                 # mechanism name, never a secret
    permission_boundary: str  # level 0..4 max
    availability: str         # VERIFIED_CONNECTED | CONNECTED_LIMITED | ...
    execution: str            # what it may actually execute
    limitations: list[str]
    dependencies: list[str]
    evidence: list[str]       # timestamps + observation methods
```

`CapabilityAnalyzer` derives capability tags from **observed behavior** (interface
probe, test execution, artifact inspection), not from self-declared config.

## 3. Discovery Methods (read-only)

- Filesystem observation (`/root`, project dirs) — passive.
- Interface probes with short timeouts (`curl /status`, `/health`) — passive reads.
- Reading existing registries (Aimove `fabric.json`, escalation intake dirs).
- No service startup, no package installs, no writes outside `agent/docs|data`.

## 4. Classified Inventory (2026-11-09)

### BLACKBOX — VERIFIED_CONNECTED
Core engineering/analysis engine. Evidence: git HEAD `6143350`; SSE modernization
pipeline (INTEGRATION_STATUS.md). Capabilities: code analysis, md reports, tests.

### Internal AGENT — VERIFIED_CONNECTED
Supervision layer. Evidence: code reviewed this mission; 7/7 tests PASS;
capabilities: monitor, audit-chain, hash-analysis, workspace factory.

### Factory Agent — VERIFIED_CONNECTED
Independent software production in `agent/workspace/` only, owner-gated.
Evidence: test_create_and_run, test_no_protected_write PASS.

### Sovereign (fabric) — VERIFIED_CONNECTED
Coordination fabric at `http://127.0.0.1:4747` (lease 120000ms).
Observed agents + mandates: scout [scout], builder [build], fahs-worker,
researcher, guardian, blackbox-modernizer, llm-modernizer, repo_scout.
Limitation: single-host HTTP, no external transport.

### AIMOVE — VERIFIED_CONNECTED
Agent execution infrastructure (fabric runtime + `aimove.mjs` CLI: submit/agents/
tasks/tasks.json). Historical: 292 done / 22 failed / stale probes correctly
unclaimable. Note: failed-task history 7.0% — adequate for retries, not silent.

### Bridge — VERIFIED_CONNECTED
Linux↔Android mirror sync, `bridge.py out/in`, append-mode audit, verify-total.
Evidence: `sync-out: copied=1 verified-total=39` 2026-11-09.

### NEXUS — OFFLINE
`/root/NEXUS-OUTPUT` exists (empty, mtime Nov 3); `:8000/health` connection refused.
No capability can be assumed. Any mission requiring NEXUS ⇒ blocked, report `OFFLINE`.

### Human Developers — UNVERIFIED
No identity system in production (OWNER_IDENTITY_DESIGN.md is design-only).
Channel: owner relays prompts manually. Never auto-classify as connected.

### External AI Agents — UNVERIFIED
No verified endpoint, credential system or protocol. This design **ends** here for
them; any future integration is a new mission with owner approval. UNSUPPORTED today.

### Company Projects — REGISTERED_ONLY
Concept and storage design exist (COMPANY_PROJECT_STORAGE.md). No runtime registry
entries. Project ids may be declared at mission time but data isolation (Cross-Ref:
MISSION_CONTEXT_MANAGEMENT.md §4) must pre-exist before any Level≥2 mission.

## 5. Registry Operations

`discover()` passive sweep; `probe(name)` interface check; `classify(name)` evidence
review; `record/provide(name)` CRUD restricted to Internal AGENT identity in audit
chain. Every availability change appends to `agent/data/audit.jsonl`.

## 6. Prohibited

- Inventing endpoints, ports, commands for unverified participants.
- Stored tokens/keys in records (mirror of registry redaction list).
- Promoting a participant's class without a new evidence line.
