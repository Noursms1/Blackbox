"""SaaS router: auth, organizations, projects (tenant), storage, system, agents. Mounted by app.py."""
import json
import pathlib
import secrets
import time
import uuid
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, FileResponse
from json import loads

from config import Config
from db import Database
from crypto import encrypt, decrypt
import auth as authmod
from storage import LocalStorageProvider, BrowserDownloadProvider
from storage import drive as drive_mod
from registry import sync_registry

router = APIRouter()

def _db(request: Request) -> Database:
    return request.app.state.saas_db

def _user(request: Request) -> dict | None:
    return authmod.get_session_user(_db(request), request)

def _anon_ok() -> bool:
    return Config.AUTH_REQUIRED is False

def _need_user(request: Request, session: dict | None) -> JSONResponse | None:
    if session is None and Config.AUTH_REQUIRED:
        return JSONResponse({"error": "authentication required"}, status_code=401)
    # anonymous dev allowed if AUTH_REQUIRED false
    return None

def _org_of(request: Request, session: dict | None) -> str | None:
    return session.get("organization_id") if session else None

def _correlation(request: Request = None) -> str:
    return secrets.token_urlsafe(8)

def _audit(request: Request, action: str, rtype: str, rid: str, cid: str):
    s = _user(request)
    authmod.audit(_db(request), s["user_id"] if s else None, s.get("organization_id") if s else None, action, rtype, rid, cid)

# ---------------------------------------------------------------- auth
@router.get("/login")
async def login_page():
    try:
        p = pathlib.Path(__file__).resolve().parent / "static" / "login.html"
        if p.exists():
            return HTMLResponse(p.read_text(encoding="utf-8"))
    except Exception:
        pass
    return HTMLResponse("<html><body><h1>Sign in</h1><a href='/auth/google'>Sign in with Google</a><p id='err'></p></body></html>")

@router.get("/auth/google")
async def auth_google(request: Request):
    if not authmod.check_rate(request.client.host if request.client else "anon"):
        return JSONResponse({"error": "rate limited"}, status_code=429)
    if not Config.google_configured():
        return JSONResponse({"error": "Google OAuth NOT_CONFIGURED (set GOOGLE_CLIENT_ID/SECRET/REDIRECT_URI). Use test login when ALLOW_TEST_AUTH=1 for local E2E."}, status_code=503)
    try:
        from google_auth_oauthlib.flow import Flow
    except Exception as e:
        return JSONResponse({"error": f"google-auth-oauthlib missing: {e}"}, status_code=503)
    client_config = {"web": {"client_id": Config.GOOGLE_CLIENT_ID, "client_secret": Config.GOOGLE_CLIENT_SECRET, "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                             "token_uri": "https://oauth2.googleapis.com/token", "redirect_uris": [Config.GOOGLE_REDIRECT_URI]}}
    flow = Flow.from_client_config(client_config, scopes=["openid", "email", "profile", "https://www.googleapis.com/auth/drive.file"], redirect_uri=Config.GOOGLE_REDIRECT_URI)
    state = authmod.session_serializer().dumps({"nonce": secrets.token_urlsafe(8), "ts": int(time.time())})
    url, _ = flow.authorization_url(access_type="offline", include_granted_scopes="true", prompt="consent", state=state)
    resp = RedirectResponse(url)
    resp.set_cookie("bb_oauth_state", state, httponly=True, secure=authmod.is_secure_cookie(request), samesite="lax", max_age=600)
    return resp

@router.get("/auth/google/callback")
async def auth_callback(request: Request, code: str = "", state: str = ""):
    cookie_state = request.cookies.get("bb_oauth_state", "")
    if not state or state != cookie_state:
        return JSONResponse({"error": "invalid state"}, status_code=400)
    try:
        authmod.session_serializer().loads(state, max_age=600)
    except Exception:
        return JSONResponse({"error": "state expired"}, status_code=400)
    try:
        from google_auth_oauthlib.flow import Flow
        from google.oauth2.id_token import verify_oauth2_token
        from google.auth.transport import requests as greq
        client_config = {"web": {"client_id": Config.GOOGLE_CLIENT_ID, "client_secret": Config.GOOGLE_CLIENT_SECRET, "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                                 "token_uri": "https://oauth2.googleapis.com/token", "redirect_uris": [Config.GOOGLE_REDIRECT_URI]}}
        flow = Flow.from_client_config(client_config, scopes=["openid", "email", "profile", "https://www.googleapis.com/auth/drive.file"], redirect_uri=Config.GOOGLE_REDIRECT_URI)
        flow.fetch_token(code=code)
        creds = flow.credentials
        userinfo = verify_oauth2_token(creds.id_token, greq.Request(), Config.GOOGLE_CLIENT_ID)
        user = authmod.upsert_user(_db(request), userinfo["sub"], userinfo.get("email", ""), userinfo.get("name", ""), userinfo.get("picture", ""))
        db = _db(request)
        db.execute("INSERT OR REPLACE INTO tokens (user_id, provider, access_token_encrypted, refresh_token_encrypted, token_expiry, scopes, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                   (user["id"], "google", encrypt(creds.token), encrypt(creds.refresh_token) if creds.refresh_token else None, creds.expiry.timestamp() if creds.expiry else None,
                    "openid email profile drive.file", time.time(), time.time()))
        db.execute("INSERT OR REPLACE INTO storage_connections (user_id, provider, connection_status, folder_id, configuration, created_at) VALUES (?,?,?,?,?,?)",
                   (user["id"], "google_drive", "CONNECTED", "", "{}", time.time()))
        sid, csrf = authmod.create_session(db, user, user.get("organization_id"))
        resp = RedirectResponse("/")
        resp.set_cookie("bb_session", sid, httponly=True, secure=authmod.is_secure_cookie(request), samesite="lax", max_age=int(Config.SESSION_TTL_H * 3600))
        resp.set_cookie("bb_csrf", csrf, httponly=True, secure=authmod.is_secure_cookie(request), samesite="lax", max_age=int(Config.SESSION_TTL_H * 3600))
        resp.delete_cookie("bb_oauth_state")
        _audit(request, "login", "user", str(user["id"]), _correlation(request))
        return resp
    except Exception as e:
        return JSONResponse({"error": f"oauth failed: {e}"}, status_code=400)

@router.get("/api/auth/me")
async def me(request: Request):
    s = _user(request)
    if not s:
        if _anon_ok():
            return JSONResponse({"user": None, "anonymous": True})
        return JSONResponse({"error": "not logged in"}, status_code=401)
    return JSONResponse({"user": {"email": s.get("email"), "display_name": s.get("display_name"), "avatar_url": s.get("avatar_url")}, "organization_id": s.get("organization_id")})

@router.post("/api/auth/logout")
@router.post("/auth/logout")
async def logout(request: Request):
    if not authmod.csrf_check(request):
        return JSONResponse({"error": "CSRF"}, status_code=403)
    authmod.revoke_session(_db(request), request.cookies.get("bb_session"))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("bb_session")
    resp.delete_cookie("bb_csrf")
    return resp

@router.post("/api/auth/test/login")
async def test_login(request: Request, payload: dict):
    if not Config.ALLOW_TEST_AUTH:
        return JSONResponse({"error": "TEST_AUTH disabled (set ALLOW_TEST_AUTH=1 for local E2E only)"}, status_code=403)
    sub = str(payload.get("google_sub") or "test_1").strip()
    email = str(payload.get("email") or f"{sub}@test.local").lower()
    db = _db(request)
    user = authmod.upsert_user(db, sub, email, payload.get("display_name", "Test " + sub), "")
    sid, csrf = authmod.create_session(db, user, user.get("organization_id"))
    resp = JSONResponse({"ok": True, "user_id": user["id"], "organization_id": user.get("organization_id")})
    resp.set_cookie("bb_session", sid, httponly=True, samesite="lax", max_age=int(Config.SESSION_TTL_H * 3600))
    resp.set_cookie("bb_csrf", csrf, httponly=True, samesite="lax", max_age=int(Config.SESSION_TTL_H * 3600))
    return resp

# ---------------------------------------------------------------- organizations
@router.get("/api/organizations")
async def orgs(request: Request):
    s = _user(request)
    if s is None and _anon_ok():
        return JSONResponse({"organizations": []})
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    rows = _db(request).execute("SELECT o.* FROM organizations o JOIN memberships m ON m.organization_id = o.id WHERE m.user_id = ? AND m.status = 'ACTIVE'", (s["user_id"],), fetch="all")
    return JSONResponse({"organizations": [{"id": r["id"], "name": r["name"], "plan": r["plan"], "status": r["status"]} for r in rows]})

@router.post("/api/organizations")
async def org_create(request: Request, payload: dict):
    if not authmod.csrf_check(request):
        return JSONResponse({"error": "CSRF"}, status_code=403)
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    org_id = "org_" + uuid.uuid4().hex[:12]
    db = _db(request)
    db.execute("INSERT INTO organizations (id, name, owner_user_id, plan, status, created_at) VALUES (?,?,?,?,?,?)",
               (org_id, payload.get("name", "Org"), s["user_id"], "FREE", "ACTIVE", time.time()))
    db.execute("INSERT INTO memberships (organization_id, user_id, role, status, created_at) VALUES (?,?,?,?,?)",
               (org_id, s["user_id"], "OWNER", "ACTIVE", time.time()))
    _audit(request, "org_create", "organization", org_id, _correlation(request))
    return JSONResponse({"id": org_id, "name": payload.get("name")})

@router.get("/api/organizations/{org_id}")
async def org_get(request: Request, org_id: str):
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    row = _db(request).execute("SELECT role, status FROM memberships WHERE organization_id = ? AND user_id = ?", (org_id, s["user_id"]), fetch="one")
    if not row or (row["status"] or "") != "ACTIVE":
        return JSONResponse({"error": "not found"}, status_code=404)
    return JSONResponse({"id": org_id, "role": row["role"]})

@router.get("/api/organizations/{org_id}/members")
async def org_members(request: Request, org_id: str):
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    # caller must be ACTIVE member of target org
    caller = _db(request).execute("SELECT 1 FROM memberships WHERE organization_id=? AND user_id=? AND status='ACTIVE'", (org_id, s["user_id"]), fetch="one")
    if not caller:
        return JSONResponse({"error": "not found"}, status_code=404)
    rows = _db(request).execute("SELECT u.email, u.display_name, m.role FROM memberships m JOIN users u ON u.id = m.user_id WHERE m.organization_id = ? AND m.status='ACTIVE'", (org_id,), fetch="all")
    if not rows:
        return JSONResponse({"error": "forbidden"}, status_code=403)
    return JSONResponse({"members": [{"email": r["email"], "role": r["role"]} for r in rows]})

# ---------------------------------------------------------------- projects (SaaS)
@router.post("/api/projects")
async def project_create_saas(request: Request, payload: dict):
    if not authmod.csrf_check(request):
        return JSONResponse({"error": "CSRF"}, status_code=403)
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    name = str(payload.get("name", "untitled")).strip()
    if not name:
        return JSONResponse({"error": "name required"}, status_code=400)
    org_id = s.get("organization_id") or payload.get("organization_id") or "org_anon"
    project_id = uuid.uuid4().hex[:12]
    db = _db(request)
    db.execute("INSERT INTO projects (id, organization_id, owner_user_id, name, engine_id, configuration, storage_policy, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
               (project_id, org_id, s["user_id"], name, payload.get("engine_id", "blackbox"), json.dumps(payload.get("configuration", {})), json.dumps(payload.get("storage_policy", {})), time.time(), time.time()))
    ws = pathlib.Path(__file__).resolve().parent / "workspaces" / project_id
    ws.mkdir(parents=True, exist_ok=True)
    _audit(request, "project_create", "project", project_id, _correlation(request))
    return JSONResponse({"id": project_id, "name": name, "organization_id": org_id, "workspace": str(ws)})

@router.get("/api/projects/{project_id}")
async def project_get_saas(request: Request, project_id: str):
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    row = _db(request).execute("SELECT * FROM projects WHERE id = ?", (project_id,), fetch="one")
    if not row:
        return JSONResponse({"error": "not found"}, status_code=404)
    # object-level: only ACTIVE members
    member = _db(request).execute("SELECT role, status FROM memberships WHERE organization_id = ? AND user_id = ?", (row["organization_id"], s["user_id"]), fetch="one")
    if not member or (member["status"] or "") != "ACTIVE":
        return JSONResponse({"error": "not found"}, status_code=404)
    return JSONResponse({"id": row["id"], "name": row["name"], "organization_id": row["organization_id"], "engine_id": row["engine_id"]})

# ---------------------------------------------------------------- storage
@router.get("/api/storage")
async def storage_root(request: Request):
    s = _user(request)
    if s is None and not _anon_ok():
        return JSONResponse({"error": "auth required"}, status_code=401)
    local = LocalStorageProvider(pathlib.Path(Config.STORAGE_ROOT))
    return JSONResponse({"providers": [
        {"id": "LOCAL_DEVICE", "name": "Local device / server", "health": local.health_check()},
        {"id": "GOOGLE_DRIVE", "name": "Google Drive", "health": await drive_status(request)},
        {"id": "BROWSER_DOWNLOAD", "name": "Browser download", "health": {"status": "OK"}},
    ]})

async def drive_status(request: Request) -> dict:
    s = _user(request)
    if not s:
        return {"status": "ANONYMOUS"}
    if not Config.google_configured():
        return {"status": "NOT_CONFIGURED"}
    row = _db(request).execute("SELECT * FROM tokens WHERE user_id = ? AND provider = 'google'", (s["user_id"],), fetch="one")
    if not row:
        return {"status": "NOT_CONNECTED"}
    try:
        return drive_mod.drive_health(decrypt(row["access_token_encrypted"]))
    except Exception as e:
        return {"status": "ERROR", "error": str(e)[:200]}

@router.get("/api/storage/drive/status")
async def drive_status_route(request: Request):
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    return JSONResponse(await drive_status(request))

@router.get("/api/storage/drive/folders")
async def drive_folders(request: Request, folder_id: str = ""):
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    row = _db(request).execute("SELECT * FROM tokens WHERE user_id = ? AND provider = 'google'", (s["user_id"],), fetch="one")
    if not row:
        return JSONResponse({"error": "Drive NOT_CONNECTED"}, status_code=400)
    try:
        svc = drive_mod.create_drive_service(decrypt(row["access_token_encrypted"]))
        return JSONResponse({"folders": drive_mod.list_folders(svc, folder_id or None)})
    except Exception as e:
        return JSONResponse({"error": str(e)[:500]}, status_code=400)

@router.post("/api/storage/drive/folders")
async def drive_create_folder(request: Request, payload: dict):
    if not authmod.csrf_check(request):
        return JSONResponse({"error": "CSRF"}, status_code=403)
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    name = str(payload.get("name", "")).strip()
    if not name:
        return JSONResponse({"error": "name required"}, status_code=400)
    row = _db(request).execute("SELECT * FROM tokens WHERE user_id = ? AND provider = 'google'", (s["user_id"],), fetch="one")
    if not row:
        return JSONResponse({"error": "Drive NOT_CONNECTED"}, status_code=400)
    try:
        svc = drive_mod.create_drive_service(decrypt(row["access_token_encrypted"]))
        _db(request).execute("UPDATE storage_connections SET folder_id = ? WHERE user_id = ? AND provider = 'google_drive'", (payload.get("folder_id", ""), s["user_id"]))
        return JSONResponse(drive_mod.create_folder(svc, name, payload.get("parent_id") or None))
    except Exception as e:
        return JSONResponse({"error": str(e)[:500]}, status_code=400)

@router.post("/api/storage/drive/upload")
async def drive_upload(request: Request, payload: dict):
    if not authmod.csrf_check(request):
        return JSONResponse({"error": "CSRF"}, status_code=403)
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    job_id = str(payload.get("job_id", ""))
    rec = request.app.state.jm.get(job_id) if hasattr(request.app.state, "jm") else None
    if not rec:
        return JSONResponse({"error": "job not found"}, status_code=404)
    zip_path = pathlib.Path(rec.get("out_dir", "")).parent / f"{job_id}.zip"
    if not zip_path.exists():
        return JSONResponse({"error": "artifact not packaged; run job first"}, status_code=404)
    row = _db(request).execute("SELECT * FROM tokens WHERE user_id = ? AND provider = 'google'", (s["user_id"],), fetch="one")
    if not row:
        return JSONResponse({"error": "Drive NOT_CONNECTED"}, status_code=400)
    try:
        svc = drive_mod.create_drive_service(decrypt(row["access_token_encrypted"]))
        folder_id = _db(request).execute("SELECT folder_id FROM storage_connections WHERE user_id = ? AND provider = 'google_drive'", (s["user_id"],), fetch="one")
        out = drive_mod.upload_zip(svc, zip_path, folder_id["folder_id"] if folder_id else None)
        _audit(request, "drive_upload", "job", job_id, _correlation(request))
        return JSONResponse(out)
    except Exception as e:
        return JSONResponse({"error": str(e)[:500]}, status_code=400)

@router.post("/api/storage/drive/disconnect")
async def drive_disconnect(request: Request):
    if not authmod.csrf_check(request):
        return JSONResponse({"error": "CSRF"}, status_code=403)
    s = _user(request)
    if s is None:
        return JSONResponse({"error": "auth required"}, status_code=401)
    _db(request).execute("DELETE FROM tokens WHERE user_id = ? AND provider = 'google'", (s["user_id"],))
    _db(request).execute("UPDATE storage_connections SET connection_status = 'DISCONNECTED' WHERE user_id = ? AND provider = 'google_drive'", (s["user_id"],))
    return JSONResponse({"ok": True})

@router.get("/api/storage/local/validate")
async def local_validate(request: Request, path: str = ""):
    root = pathlib.Path(Config.STORAGE_ROOT)
    local = LocalStorageProvider(root)
    target = pathlib.Path(path) if path else root
    try:
        if Config.ENVIRONMENT != "development" and target.is_absolute():
            # only allow under STORAGE_ROOT (or C:\\Blackbox_Outputs when running on Windows local)
            try:
                target.resolve().relative_to(root.resolve())
            except Exception:
                if not (target.as_posix().startswith("C:\\Blackbox_Outputs") and target.drive == "C:"):
                    return JSONResponse({"ok": False, "error": "outside allowed storage root"}, status_code=403)
        return JSONResponse(local.health_check())
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)})

# ---------------------------------------------------------------- system / agents / registry / plans
@router.get("/api/system/status")
async def system_status(request: Request):
    rows = sync_registry(_db(request), Config.AIMOVE_BASE_URL, Config.NEXUS_BASE_URL, Config.SOVEREIGN_ROOT)
    bridge_head = ""
    try:
        import subprocess as _sp
        bridge_head = _sp.run(["git", "-C", Config.BRIDGE_ROOT, "log", "--oneline", "-1"], capture_output=True, text=True, timeout=3).stdout.strip()
    except Exception:
        bridge_head = "unknown"
    return JSONResponse({"engines": rows, "bridge_head": bridge_head, "database": "ok", "ts": time.time()})

@router.get("/api/system/integrations")
async def system_integrations(request: Request):
    rows = _db(request).execute("SELECT * FROM engine_registry ORDER BY engine_id", fetch="all")
    if not rows:
        rows = sync_registry(_db(request), Config.AIMOVE_BASE_URL, Config.NEXUS_BASE_URL, Config.SOVEREIGN_ROOT)
        return JSONResponse({"integrations": rows})
    return JSONResponse({"integrations": [{"engine_id": r["engine_id"], "health_status": r["health_status"], "integration_status": r["integration_status"],
                                           "capabilities": json.loads(r["capabilities"] or "[]"), "last_verified_at": r["last_verified_at"]} for r in rows]})

@router.get("/api/system/audit")
async def system_audit(request: Request, limit: int = 30):
    from config import Config
    s = _user(request)
    if s is None and Config.AUTH_REQUIRED:
        return JSONResponse({"error": "auth required"}, status_code=401)
    if s is not None and s.get("organization_id"):
        rows = _db(request).execute("SELECT * FROM audit_logs WHERE organization_id = ? ORDER BY timestamp DESC LIMIT ?", (s["organization_id"], limit), fetch="all")
    else:
        if Config.AUTH_REQUIRED:
            return JSONResponse({"error": "auth required"}, status_code=401)
        rows = _db(request).execute("SELECT * FROM audit_logs ORDER BY timestamp DESC LIMIT ?", (limit,), fetch="all")
    return JSONResponse({"audit": [{"action": r["action"], "resource": f"{r['resource_type']}/{r['resource_id']}", "ts": r["timestamp"]} for r in rows]})

@router.get("/api/agents")
@router.get("/api/agents/health")
async def agents_list(request: Request):
    try:
        import urllib.request as _ur
        with _ur.urlopen(f"{Config.AIMOVE_BASE_URL.rstrip('/')}/status", timeout=3) as r:
            data = json.loads(r.read().decode())
            agents = [{"name": a.get("name"), "state": a.get("state"), "capabilities": a.get("capabilities", [])} for a in data.get("agents", [])]
    except Exception as e:
        return JSONResponse({"status": "OFFLINE", "error": "AIMOVE FABRIC OFFLINE", "agents": [], "correlation_id": _correlation(request)})
    return JSONResponse({"status": "online", "agents": agents, "correlation_id": _correlation(request)})

@router.get("/api/agents/{agent_id}/capabilities")
async def agent_caps(request: Request, agent_id: str):
    rows = sync_registry(_db(request), Config.AIMOVE_BASE_URL, Config.NEXUS_BASE_URL, Config.SOVEREIGN_ROOT)
    for r in rows:
        if r["engine_id"] == agent_id:
            return JSONResponse({"engine_id": agent_id, "capabilities": r["capabilities"], "health_status": r["health_status"]})
    return JSONResponse({"error": "unknown engine"}, status_code=404)

PLANS = {"FREE": {"monthly_job_limit": 10, "monthly_storage_mb": 200, "max_upload_mb": 20, "concurrent_jobs": 1, "team_members": 1},
         "PRO": {"monthly_job_limit": 100, "monthly_storage_mb": 5000, "max_upload_mb": 100, "concurrent_jobs": 3, "team_members": 5},
         "TEAM": {"monthly_job_limit": 500, "monthly_storage_mb": 20000, "max_upload_mb": 200, "concurrent_jobs": 10, "team_members": 25},
         "ENTERPRISE": {"monthly_job_limit": 10000, "monthly_storage_mb": 100000, "max_upload_mb": 500, "concurrent_jobs": 50, "team_members": 1000}}

@router.get("/api/organizations/{org_id}/entitlements")
async def entitlements(request: Request, org_id: str):
    s = _user(request)
    if s is None or s.get("organization_id") != org_id:
        return JSONResponse({"error": "forbidden"}, status_code=403)
    row = _db(request).execute("SELECT plan FROM organizations WHERE id = ?", (org_id,), fetch="one")
    plan = row["plan"] if row else "FREE"
    return JSONResponse({"plan": plan, "limits": PLANS.get(plan, PLANS["FREE"])})

@router.get("/api/organizations/{org_id}/usage")
async def usage(request: Request, org_id: str):
    s = _user(request)
    if s is None or s.get("organization_id") != org_id:
        return JSONResponse({"error": "forbidden"}, status_code=403)
    rows = _db(request).execute("SELECT amount, metric FROM usage_metering WHERE organization_id = ? ORDER BY created_at DESC LIMIT 100", (org_id,), fetch="all")
    return JSONResponse({"usage": [{"metric": r["metric"], "amount": r["amount"]} for r in rows]})

@router.get("/api/storage/download")
async def storage_download(request: Request, job_id: str = ""):
    rec = request.app.state.jm.get(job_id) if hasattr(request.app.state, "jm") else None
    if not rec:
        return JSONResponse({"error": "job not found"}, status_code=404)
    s = _user(request)
    if s and rec.get("user_id") and rec["user_id"] != s["user_id"]:
        return JSONResponse({"error": "forbidden"}, status_code=403)
    zip_path = pathlib.Path(rec.get("out_dir", "")).parent / f"{job_id}.zip"
    if not zip_path.exists() or rec.get("status") != "COMPLETED":
        return JSONResponse({"error": "not ready"}, status_code=404)
    return FileResponse(str(zip_path), filename=f"blackbox_{job_id}.zip", media_type="application/zip")

def _org_of(request: Request, session=None):
    if session:
        return session.get("organization_id")
    s = _user(request)
    return s.get("organization_id") if s else None
