# README-SAAS — Multi-tenant, storage, workspace

## Architecture
ONE ECOSYSTEM — INDEPENDENT ENGINES: BLACKBOX workspace + AIMOVE fabric + SOVEREIGN knowledge/audit + NEXUS + BRIDGE (controlled sync, Gate 5 CLOSED).

## Multi-tenancy
- `users/tokens/organizations/memberships/projects/sessions/jobs/job_events/storage_connections/audit_logs/engine_registry/usage_metering`
- Tenancy enforced backend: every project/job/file checks `user_id+organization_id`.
- Roles: OWNER/ADMIN/DEVELOPER/MEMBER/VIEWER (permissions in `web/auth.py`). Cross-tenant reads return `403`.

## Storage
- LOCAL_DEVICE (server path under `STORAGE_ROOT`, verify SHA256; `C:\Blackbox_Outputs` only if backend runs on that Windows host).
- GOOGLE_DRIVE (`drive.file`, `Blackbox_Results` folder, resumable upload, verified link, never public by default).
- BROWSER_DOWNLOAD (`/api/storage/download?job_id=`).
- Job flow: QUEUED→RUNNING→TESTING→PACKAGING→UPLOADING→VERIFYING→COMPLETED (destination verified before OK).

## Workspace
Dashboard/Projects/Agents/Storage/Activity/Settings — all panels call real APIs (`/api/system/status`, `/api/agents`, `/api/jobs`, `/api/storage`). No fake stats.

## Run
```bash
pip install -r requirements.txt
cp .env.example .env  # fill secrets
uvicorn app:app --host 127.0.0.1 --port 8000
```
## Plans
FREE/PRO/TEAM/ENTERPRISE entitlements via `/api/organizations/{id}/entitlements`; metering in `usage_metering` (real events only).
