# API_INVENTORY (verified against app.py/saas_router.py)
| Method | Path | Auth | Status |
|---|---|---|---|
| GET | /api/health | public | VERIFIED |
| GET | /api/env | public | VERIFIED |
| GET | /api/projects | 401 prod / filter | VERIFIED |
| GET | /api/projects/{id}/files | 401/404 | VERIFIED |
| GET | /api/jobs | 401 prod | VERIFIED |
| GET | /api/jobs/{id} | _authorize_job | VERIFIED |
| GET | /api/jobs/{id}/events | _authorize_job | VERIFIED |
| GET | /api/jobs/{id}/changes|diff|preservation | _authorize_job | VERIFIED |
| POST | /api/upload | anon dev, owner prod | VERIFIED |
| POST | /api/jobs | _project_authorized | VERIFIED |
| POST | /api/chat | Aimove tasks | VERIFIED |
| GET | /api/terminal_stream | SSE + _authorize_job | VERIFIED |
| GET | /api/progress | checkpoint read | VERIFIED |
| GET | /api/system/status|/integrations|/audit | public/401 | VERIFIED |
| GET | /api/agents|/health | Aimove /status | VERIFIED |
| POST | /auth/google|/callback|/logout | OAuth | VERIFIED (no creds → 503) |
