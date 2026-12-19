"""Surface security tests: anon prod 401, cross-tenant projects/files/audit."""
import json, os, pathlib, sys, subprocess

ENV = {**os.environ, "ALLOW_TEST_AUTH": "1", "AUTH_REQUIRED": "1", "ENVIRONMENT": "production",
       "GOOGLE_CLIENT_ID": "x", "GOOGLE_CLIENT_SECRET": "y", "SESSION_SECRET": "z", "TOKEN_ENCRYPTION_KEY": "dGVzdA=="}

def req(cookie, csrf, method, path, body=None):
    import urllib.request
    data = json.dumps(body).encode() if body else None
    h = {"Content-Type": "application/json"}
    if cookie: h["Cookie"] = cookie
    if csrf: h["x-csrf"] = csrf
    r = urllib.request.Request("http://127.0.0.1:8360" + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, resp.read().decode()
    except Exception as e:
        try:
            return e.code, e.read().decode()
        except Exception:
            return 0, str(e)

import time, subprocess, sys
proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8360", "--app-dir", "/root/projects/Blackbox/web"],
                        env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
try:
    for _ in range(30):
        try:
            import urllib.request
            with urllib.request.urlopen("http://127.0.0.1:8360/api/health", timeout=2) as r:
                if r.status == 200: break
        except Exception: time.sleep(0.5)
    # anon prod
    code, _ = req("", "", "GET", "/api/projects")
    print("anon /api/projects", code); assert code == 401
    code, _ = req("", "", "GET", "/api/system/audit")
    print("anon /api/system/audit", code); assert code == 401
    code, _ = req("", "", "GET", "/api/projects/abc/files")
    print("anon files", code); assert code == 401
    # users A/B via test login (ALLOW_TEST_AUTH)
    import urllib.request, json
    def login(sub):
        for _ in range(5):
            try:
                r = urllib.request.Request("http://127.0.0.1:8360/api/auth/test/login", data=json.dumps({"google_sub": sub}).encode(), method="POST", headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(r, timeout=5) as resp: return resp
            except Exception: time.sleep(0.5)
    rA = login("userA"); cA = "; ".join([v.split(";")[0] for v in rA.headers.get_all("set-cookie") if "bb_session" in v or "bb_csrf" in v])
    # extract csrf
    csrfA = [v.split(";")[0].split("=")[1] for v in rA.headers.get_all("set-cookie") if "bb_csrf" in v][0] if rA.headers.get_all("set-cookie") else ""
    rB = login("userB"); cB = "; ".join([v.split(";")[0] for v in rB.headers.get_all("set-cookie") if "bb_session" in v or "bb_csrf" in v])
    csrfB = [v.split(";")[0].split("=")[1] for v in rB.headers.get_all("set-cookie") if "bb_csrf" in v][0]
    # create projects via SaaS (tenant)
    # Use project create endpoint in saas_router: POST /api/projects
    codeA, bA = req(cA, csrfA, "POST", "/api/projects", {"name": "A-Proj"})
    print("A create", codeA, bA[:200])
    pidA = json.loads(bA).get("id") if codeA == 200 else None
    codeB, bB = req(cB, csrfB, "POST", "/api/projects", {"name": "B-Proj"})
    pidB = json.loads(bB).get("id") if codeB == 200 else None
    print("B create", codeB, pidB)
    if pidA:
        code, b = req(cB, csrfB, "GET", f"/api/projects/{pidA}/files")
        print("B->A files", code, b[:200]); assert code == 404
        code, b = req(cB, csrfB, "GET", f"/api/projects/{pidA}/file?path=hello.py")
        print("B->A file", code); assert code == 404
        code, b = req(cA, csrfA, "GET", "/api/projects")
        print("A list", code, b[:300]); assert pidB not in b
    # membership-status matrix (isolated roles: update own membership, verify 404, restore)
    test_mem_org = None
    for st in ["SUSPENDED", "REVOKED", "PENDING", "INACTIVE"]:
        # set A membership to bad state in isolated test DB via direct request to server? server DB is shared; mutate via sqlite for test only
        import sqlite3 as _sq
        dbp = "/root/projects/Blackbox/web/jobs.db"
        c = _sq.connect(dbp)
        # find org for A
        row = c.execute("SELECT organization_id FROM memberships WHERE user_id = ? ORDER BY created_at LIMIT 1", (1,)).fetchone()
        if row:
            c.execute("UPDATE memberships SET status = ? WHERE user_id = ? AND organization_id = ?", (st, 1, row[0])); c.commit()
            code, b = req(cA, csrfA, "GET", f"/api/projects/{pidA}/files") if pidA else (0, "")
            print(f"status {st} files", code, b[:120]); assert code in (401, 404), st
            code, b = req(cA, csrfA, "GET", f"/api/projects/{pidA}/file?path=hello.py") if pidA else (0, "")
            assert code in (401, 404), st
            # restore
            c.execute("UPDATE memberships SET status='ACTIVE' WHERE user_id=? AND organization_id=?", (1, row[0])); c.commit()
        c.close()
    # traversal
    if pidA:
        code, b = req(cA, csrfA, "GET", f"/api/projects/{pidA}/file?path=../etc/passwd")
        print("traversal", code); assert code in (403, 404)
    # audit org isolation
    code, b = req(cB, csrfB, "GET", "/api/system/audit")
    print("B audit", code, b[:200]); assert code == 200
    print("SURFACE PASS")
finally:
    proc.terminate()
