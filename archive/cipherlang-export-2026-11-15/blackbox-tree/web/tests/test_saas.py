"""SaaS cross-tenant + storage + registry tests (unittest, test-auth mode)."""
import json
import os
import sys
import time
import subprocess
import pathlib
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:8345"
PY = sys.executable
WEB = pathlib.Path(__file__).resolve().parents[1]

# launch with test auth
env = {**os.environ, "ALLOW_TEST_AUTH": "1", "SESSION_SECRET": "test-secret-for-ci",
       "TOKEN_ENCRYPTION_KEY": os.environ.get("TOKEN_ENCRYPTION_KEY", "")}

def req(method, path, body=None, cookie=None, timeout=10, csrf=""):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    headers = {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = cookie
    if csrf:
        headers["x-csrf"] = csrf
    r = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            txt = resp.read().decode(errors="replace")
            return resp.status, json.loads(txt or "{}"), resp.headers
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(txt or "{}"), e.headers
        except Exception:
            return e.code, {"raw": txt[:500]}, e.headers

def parse_cookies(headers):
    # returns cookie header string for follow-ups
    vals = []
    for k, v in headers.items():
        if k.lower() == "set-cookie":
            vals.append(v.split(";")[0])
    # headers.get_all if available
    try:
        for v in headers.getlist("set-cookie"):
            vals.append(v.split(";")[0])
    except Exception:
        pass
    return "; ".join(vals)

class TestSaaS(unittest.TestCase if False else object):
    pass

import unittest

class TestSaaS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = subprocess.Popen([PY, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8345", "--app-dir", str(WEB)],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for _ in range(30):
            try:
                code, _, _ = req("GET", "/api/health", timeout=2)
                if code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("uvicorn start failed")
        # users A/B
        def login(sub):
            code, j, h = req("POST", "/api/auth/test/login", {"google_sub": sub, "email": f"{sub}@t.local"})
            assert code == 200, (code, j)
            cookie = parse_cookies(h)
            # extract csrf
            csrf = ""
            for part in cookie.split("; "):
                if part.startswith("bb_csrf="):
                    csrf = part.split("=", 1)[1]
            return cookie, csrf, j
        cls.cookieA, cls.csrfA, cls.userA = login("userA")
        cls.cookieB, cls.csrfB, cls.userB = login("userB")

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()

    def test_cross_tenant_projects(self):
        code, j, _ = req("POST", "/api/projects", {"name": "A-Only"}, cookie=self.cookieA, csrf=self.csrfA)
        self.assertEqual(code, 200)
        pid = j["id"]
        # B should get 403
        code2, j2, _ = req("GET", f"/api/projects/{pid}", cookie=self.cookieB)
        self.assertIn(code2, (403, 404))
        self.assertNotIn("A-Only", str(j2))

    def test_cross_tenant_org(self):
        code, j, _ = req("GET", "/api/organizations/org_1", cookie=self.cookieB)
        self.assertIn(code, (403, 404))

    def test_storage_providers(self):
        code, j, _ = req("GET", "/api/storage", cookie=self.cookieA)
        self.assertEqual(code, 200)
        ids = [p["id"] for p in j.get("providers", [])]
        self.assertIn("LOCAL_DEVICE", ids)

    def test_drive_not_configured(self):
        code, j, _ = req("GET", "/api/storage/drive/status", cookie=self.cookieA)
        self.assertIn(code, (200, 400))
        # without OAuth grant, status is NOT_CONNECTED/NOT_CONFIGURED — never claims CONNECTED
        self.assertNotEqual(j.get("status"), "CONNECTED")

    def test_registry_verified(self):
        code, j, _ = req("GET", "/api/system/status")
        self.assertEqual(code, 200)
        engines = {e["engine_id"]: e for e in j.get("engines", [])}
        self.assertIn("blackbox", engines)
        self.assertIn("aimove", engines)
        # statuses are real (HEALTHY or OFFLINE), not blanket CONNECTED
        for e in engines.values():
            self.assertIn(e["health_status"], ("HEALTHY", "OFFLINE", "CONFIGURED"))

    def test_local_storage_save_and_verify(self):
        sys.path.insert(0, str(WEB))
        from storage import LocalStorageProvider
        import tempfile
        src = pathlib.Path(tempfile.mktemp(suffix=".zip"))
        src.write_bytes(b"fake-zip-real-bytes")
        prov = LocalStorageProvider(pathlib.Path(tempfile.mkdtemp()))
        r = prov.save(src, "test.zip")
        self.assertTrue(r["ok"])
        meta = prov.get_metadata("test.zip")
        self.assertEqual(meta["size"], len(b"fake-zip-real-bytes"))
        # traversal blocked
        r2 = prov.save(src, "../evil.zip")
        self.assertFalse(r2["ok"])

    def test_oauth_not_configured(self):
        code, j, _ = req("GET", "/auth/google")
        self.assertIn(code, (503, 302, 200))
        if code == 503:
            self.assertIn("NOT_CONFIGURED", str(j))

if __name__ == "__main__":
    unittest.main(verbosity=2)
