"""Session auth, RBAC, CSRF, OAuth state, rate limiting. Server-side sessions."""
import hashlib
import json
import re
import secrets
import time
from collections import deque
from fastapi import Header, Request
from itsdangerous import URLSafeTimedSerializer
from config import Config
from db import Database
from crypto import encrypt, decrypt

CHECKS = {}  # ip -> deque[timestamps]

def check_rate(ip: str, limit: int = 30, window: int = 60) -> bool:
    now = time.time()
    dq = CHECKS.setdefault(ip, deque())
    dq.append(now)
    while dq and dq[0] < now - window:
        dq.popleft()
    return len(dq) <= limit

def session_serializer() -> URLSafeTimedSerializer:
    secret = Config.SESSION_SECRET or "dev-insecure-change-me"
    return URLSafeTimedSerializer(secret, salt="bb-oauth-state")

def csrf_check(request: Request) -> bool:
    """Double-submit: header x-csrf must equal cookie bb_csrf. Only when session present."""
    sid = request.cookies.get("bb_session")
    if not sid:
        return True
    expected = request.cookies.get("bb_csrf", "")
    got = request.headers.get("x-csrf", "")
    return bool(expected) and got == expected

def get_session_user(db: Database, request: Request) -> dict | None:
    sid = request.cookies.get("bb_session")
    if not sid:
        return None
    row = db.execute("SELECT u.id AS uid, u.google_sub, u.email, u.display_name, u.avatar_url, s.organization_id, s.id AS sess_id FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.id = ? AND s.expires_at > ?", (sid, time.time()), fetch="one")
    if not row:
        return None
    org = row["organization_id"]
    if org:
        ok = db.execute("SELECT 1 FROM memberships WHERE organization_id=? AND user_id=? AND status='ACTIVE'", (org, row["uid"]), fetch="one")
        if not ok:
            return None
    return {"user_id": row["uid"], "email": row["email"], "display_name": row["display_name"], "avatar_url": row["avatar_url"],
            "organization_id": org, "google_sub": row["google_sub"], "session_id": sid}

def create_session(db: Database, user: dict, organization_id: str | None = None, project_id: str | None = None) -> tuple[str, str]:
    sid = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    exp = time.time() + Config.SESSION_TTL_H * 3600
    db.execute("INSERT INTO sessions (id, user_id, organization_id, project_id, session_metadata, created_at, expires_at) VALUES (?,?,?,?,?,?,?)",
               (sid, user["id"], organization_id, project_id, json.dumps({"csrf": csrf}), time.time(), exp))
    # rotate csrf store in metadata for validation
    return sid, csrf

def revoke_session(db: Database, sid: str):
    if sid:
        db.execute("DELETE FROM sessions WHERE id = ?", (sid,))

def upsert_user(db: Database, google_sub: str, email: str, display_name: str, avatar_url: str) -> dict:
    email = (email or "").lower()
    now = time.time()
    db.execute("UPDATE users SET last_login_at = ? WHERE google_sub = ?", (now, google_sub))
    row = db.execute("SELECT * FROM users WHERE google_sub = ?", (google_sub,), fetch="one")
    if not row:
        # ensure personal org for new user (owner) — first organization they own
        uid = db.execute("INSERT INTO users (google_sub, email, display_name, avatar_url, account_status, created_at, updated_at, last_login_at) VALUES (?,?,?,?,?,?,?,?)",
                         (google_sub, email, display_name, avatar_url, "ACTIVE", now, now, now))
        org_id = f"org_{uid}"
        db.execute("INSERT INTO organizations (id, name, owner_user_id, plan, status, created_at) VALUES (?,?,?,?,?,?)",
                   (org_id, (display_name or email or "Personal"), uid, "FREE", "ACTIVE", now))
        db.execute("INSERT INTO memberships (organization_id, user_id, role, status, created_at) VALUES (?,?,?,?,?)",
                   (org_id, uid, "OWNER", "ACTIVE", now))
        row = db.execute("SELECT * FROM users WHERE id = ?", (uid,), fetch="one")
    else:
        uid = row["id"]
        db.execute("UPDATE users SET email = ?, display_name = ?, avatar_url = ?, updated_at = ? WHERE id = ?", (email, display_name, avatar_url, now, uid))
        row = db.execute("SELECT * FROM users WHERE id = ?", (uid,), fetch="one")
    # default org for session
    org = db.execute("SELECT organization_id FROM memberships WHERE user_id = ? AND status = 'ACTIVE' ORDER BY created_at LIMIT 1", (row["id"],), fetch="one")
    return {"id": row["id"], "email": row["email"], "display_name": row["display_name"], "avatar_url": row["avatar_url"],
            "google_sub": row["google_sub"], "organization_id": org["organization_id"] if org else None, "org": org["organization_id"] if org else None}

PERMS = {
    "OWNER": {"manage", "write", "execute", "view"},
    "ADMIN": {"manage", "write", "execute", "view"},
    "DEVELOPER": {"write", "execute", "view"},
    "MEMBER": {"write", "execute", "view"},
    "VIEWER": {"view"},
}

def role_for(db: Database, organization_id: str | None, user_id: int) -> str:
    if not organization_id or not user_id:
        return "NONE"
    row = db.execute("SELECT role, status FROM memberships WHERE organization_id = ? AND user_id = ?", (organization_id, user_id), fetch="one")
    if not row or (row["status"] or "") != "ACTIVE":
        return "NONE"
    return row["role"] if row["role"] in PERMS else "NONE"

def has_perm(db: Database, organization_id: str | None, user_id: int, perm: str) -> bool:
    return perm in PERMS.get(role_for(db, organization_id, user_id), set())

def audit(db: Database, user_id: int | None, organization_id: str | None, action: str, resource_type: str, resource_id: str, correlation_id: str = ""):
    db.execute("INSERT INTO audit_logs (user_id, organization_id, action, resource_type, resource_id, correlation_id, timestamp) VALUES (?,?,?,?,?,?,?)",
               (user_id, organization_id, action, resource_type, resource_id, correlation_id, time.time()))

def is_secure_cookie(request: Request) -> bool:
    return bool(Config.ENVIRONMENT == "production" and request.headers.get("x-forwarded-proto", "http") == "https")
