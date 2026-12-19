# COMMUNICATION_ADAPTERS

Mission: AGENT-UNIVERSAL-DIRECTION-001 | Baseline `6143350` | DESIGN ONLY

## 1. Principle

"Generate a prompt" and "dispatch a mission" are two different events. Dispatch is
`DISPATCHED` only through a **verified channel**. Missing channel ⇒ export for the
owner — never a fabricated acknowledgment (Invariant I-2/I-4).

## 2. Verified Channels Inventory (evidence 2026-11-09)

| Adapter | Transport | Evidence | Recipients | Verdict |
|---|---|---|---|---|
| Sovereign Fabric HTTP API | `http://127.0.0.1:4747` (`/status`, `/agents`, `/tasks`; `aimove.mjs` CLI) | live probes + task submissions (292 done) | Sovereign/AIMOVE-tagged agents | VERIFIED |
| Bridge file sync | `bridge.py out/in` (mirror ↔ container tree, hash-verified) | `sync-out verified-total=39` | anything reachable via filesystem twins | VERIFIED (host↔mirror) |
| Escalation intake (file drop) | `research/escalations/pending/*.json` | 2 pending files incl. 2026-11-09 windows-verification | Guardian (consumer-side) | VERIFIED (delivery); response path UNVERIFIED until consumer runs |
| Manual export | prompt text to owner (copy/paste, file in `agent/workspace/exports/`) | design; owner-confirmed dispatch only | humans / unverifiable external systems | VERIFIED-as-manual |
| NEXUS HTTP | `:8000` | connection refused | NEXUS | OFFLINE — adapter not written |
| External AI API | none | none | External AI Agents | UNSUPPORTED in this mission |

## 3. Adapter Interface (proposed)

```python
class CommAdapter(Protocol):
    name: str
    def deliver(self, envelope: dict, prompt: str) -> DispatchResult   # raises ChannelError
    def status(self) -> ChannelHealth  # verified by probe, cached ≤ 60s, on failure ⇒ NO_VERIFIED_CHANNEL
    def receive(self) -> list[FramedMessage]  # for inbound-capable channels only
```

Envelope reuses the existing agreed shape (AGENT_COMMUNICATION_PROTOCOL.md):
`{request_id, correlation_id, sender, recipient, task_id, project_id, permissions,
scope, ts}` — every hop audit-logged, no privilege inheritance across hops.

## 4. State Semantics per Adapter

- Successful `deliver()` ⇒ `DISPATCHED` **only**; acknowledgment comes from a
  received `ACK` frame or an explicit owner confirmation — never inferred.
- For manual export: state `PROMPT_READY → (owner confirms) → MANUALLY_DISPATCHED`;
  the adapter records confirming evidence (owner statement, timestamp).
- No adapter may report `COMPLETED` on behalf of a recipient. Completion is
  recipient-reported (`SELF_REPORTED`) until independently verified.

## 5. SovereignCoordinator — ownership & boundaries (B3-2)

`SovereignCoordinator` is **not** a new component. Source of truth for task
execution/leases is the fabric server itself (`/root/projects/Aimove/src/fabric.ts`,
single process, `127.0.0.1:4747`). Responsibilities:
- **Fabric** owns task lifecycle (queue, lease, worker heartbeat, run state).
- **AGENT** owns mission semantics (DAG, approvals, prompt/versioning, independent
  verification) via CommunicationAdapters + CommandRouter calling the fabric's
  verified API — it does **not** re-implement fabric coordination.
- **Bridge** owns artifact/transport sync (filesystem twins, hash-verified).
No component may re-implement another's ownership; any adapter that "coordinates"
must do so by calling the fabric's exposed API, never by shadow state.

## 6. Rules

- Reuse existing interfaces before proposing new transports (mission §6); the
  fabric API + bridge + file-drop intake already cover all currently verified paths.
- Adapter bound to 127.0.0.1 for local fabric; no new listening services (mission
  forbids starting services in this mission — everything here is design).
- Redaction applies to anything entering an envelope or log.
