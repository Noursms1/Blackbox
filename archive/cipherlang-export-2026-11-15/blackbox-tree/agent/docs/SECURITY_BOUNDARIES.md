# SECURITY_BOUNDARIES
## Session/Auth
- get_session_user: sessions + expiry; membership ACTIVE required when org present
- _authorize_job: user_id + org + ACTIVE membership EXISTS (fail-closed)
- role_for: NONE if not ACTIVE; projects/files: _project_authorized (membership ACTIVE)
- audit: org-scoped WHERE organization_id
- path: safe_resolve (traversal 403)
## Boundary tests
- anon prod 401 on jobs/projects/files/audit ✓
- cross-tenant 403/404 ✓
- traversal 403 ✓
## Remaining risks
- R-REVOCATION-DURING-RUN (checkpoint at start, not mid-run) — PARTIAL
- R-PAGINATION-MEMORY (jm.list + filter in memory) — UNVERIFIED large-scale
- R-BRIDGE-IMPLICIT (SPECS only, Gate5 closed) — VERIFIED blocked
