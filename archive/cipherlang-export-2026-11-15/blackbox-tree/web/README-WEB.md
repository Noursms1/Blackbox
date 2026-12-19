# README-WEB — Blackbox Agentic IDE

## Run (local development)
```bash
cd Blackbox/web
uvicorn app:app --host 127.0.0.1 --port 8080 --reload
# Open http://127.0.0.1:8080
# Requires Aimove Fabric on http://127.0.0.1:4747 for /api/chat (offline → explicit OFFLINE, no fake reply)
```

## API
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | `fabric` online/offline + OS/Python |
| `GET` | `/api/env` | OS/Python/platform |
| `POST` | `/api/upload` | `.zip`/file → real `blackbox scan --modernize` as a job (SSE) |
| `POST` | `/api/jobs` | Start job for existing workspace project |
| `GET` | `/api/jobs` | Durable job list (SQLite `jobs.db`) |
| `GET` | `/api/jobs/{job_id}` | Job detail; chat jobs poll Aimove live |
| `POST` | `/api/jobs/{job_id}/cancel` | Terminate subprocess |
| `GET` | `/api/jobs/{job_id}/events?after_id=` | Replay events (reconnect recovery) |
| `GET` | `/api/terminal_stream?job_id=` | SSE `stdout/stderr/agent_status/file_inspected/file_modified/test_result/progress/error/job_completed/heartbeat` |
| `GET` | `/api/progress?job_id=` | Real `checkpoint.json` → completed/total/percentage (unknown ≠ 0) |
| `GET` | `/api/projects` · `/{id}/files` · `/{id}/file?path=` | Workspace + files (traversal-blocked) |
| `GET` | `/api/jobs/{job_id}/changes` · `/{job_id}/diff?path=` | Verified SHA manifest + unified diff (secret-redacted) |
| `POST` | `/api/chat` | REAL Aimove submit; offline → `AIMOVE FABRIC OFFLINE` (503), never simulated |
| `POST` | `/api/approvals` · `/api/approvals/{id}` | Policy approval gate for destructive actions |
| `GET` | `/api/status/{task_id}` · `/api/download/{task_id}` | Legacy compat (job_id = task_id) |

## Security
- Project-root isolation (`safe_resolve` + traversal block), 20 MB upload cap, extension allowlist, zip-slip rejected.
- Commands allowlisted (only `blackbox scan`); no arbitrary shell.
- Secret redaction in logs/events/diffs; timeout 600s; per-job isolation.

## Tests
```bash
python3 web/tests/test_ide.py      # unittest (8 tests)
python3 web/tests/e2e.py           # upload → SSE → hash → Aimove → reconnect
python3 -m py_compile web/app.py web/jobs.py blackbox/cli.py
```
