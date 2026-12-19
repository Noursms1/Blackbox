# ENGINE_STATUS_MAP

| Engine | Endpoint | Status |
|---|---|---|
| BLACKBOX | GET /api/health | VERIFIED |
| AIMOVE | GET 127.0.0.1:4747/status | VERIFIED (8 agents idle) |
| SOVEREIGN | file /root/sovereign/knowledge/repos_cache.json | VERIFIED |
| NEXUS_REFORGE | GET 127.0.0.1:8000/health | OFFLINE (truthful) |
| Bridge | git log sovereign-bridge HEAD | VERIFIED (SPECS only) |

Rule: Never show HEALTHY without actual 200 (OFFLINE/CS etc honest).
