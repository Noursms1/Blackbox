# README-INTEGRATION — Registry & Fabric Contracts

## Registry
`engine_registry` populated by `sync_registry()` (real health):
- BLACKBOX: `/api/health` → HEALTHY/VERIFIED
- AIMOVE: `GET {AIMOVE_BASE_URL}/status` → agents/states (true)
- SOVEREIGN: `file:///root/sovereign/knowledge/repos_cache.json` exists → HEALTHY/CONFIGURED
- NEXUS: `GET {NEXUS_BASE_URL}/health` → HEALTHY or OFFLINE (ECONNREFUSED recorded, never faked)
States: CONFIGURED → CONNECTED → HEALTHY → EXECUTED → VERIFIED (distinct).

## Task envelope
Request: `{request_id, correlation_id, tenant_id, user_id, project_id, engine_id, operation, input_reference, permissions, timeout, created_at}`.
Result: `{request_id, correlation_id, engine_id, execution_status, result_reference, evidence, exit_code, error, completed_at}`.
One engine never marks another's work VERIFIED without path/SHA evidence.

## AIMOVE (documented, live-verified)
`GET /status|/tasks|/events`, `POST /tasks {spec:{kind:sh,command},tags}` → `{id}`, `POST /tasks/{id}/retry`. No cancel endpoint (reported). `POST /provision` needs HMAC; chat uses `/tasks` only.

## Bridge
SPECS unchanged (AIMOVE/fahs/researcher/agent_kit/soval/guardian). Blackbox mirror = manual copy then `bridge.py out` (`git add -A`). Never sync `.env`, tokens, DB, or workspaces. Gate5 CLOSED.

## Future plugins
Plugin/Workflow/Artifact Registry/Agent Memory/Gateway: add engines to `registry.py:ENGINES` + adapter implementing task envelope; do not merge source trees.
