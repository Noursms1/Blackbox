"""Aimove Fabric integration adapter — no simulated fallback."""
from __future__ import annotations
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.request
import urllib.error

FABRIC_BASE = os.environ.get("AIMOVE_FABRIC_URL", "http://127.0.0.1:4747")
OFFLINE_MSG = "AIMOVE FABRIC OFFLINE — REAL AGENT EXECUTION UNAVAILABLE."


def _auth_key() -> str:
    """Same key precedence as the Fabric (R8/R10): agent key, then provision key."""
    return os.environ.get("AIMOVE_AGENT_KEY") or os.environ.get("AIMOVE_PROVISION_KEY") or ""


def _signed_task_body(spec: dict, tags: list[str]) -> dict:
    """Body for POST /tasks, signed per R10.2.

    Canonical string is the JSON body without `hmac`, exactly as the Fabric
    recomputes it with JSON.stringify after deleting `hmac`: compact
    separators, insertion order preserved. `nonce`/`ts` are covered too, so a
    replayer cannot swap them (5-min skew window, single-use nonce).
    """
    body: dict = {"spec": spec, "tags": tags}
    key = _auth_key()
    if not key:
        # No key configured: send unsigned and let the Fabric answer its
        # explicit 503 "auth key not configured" instead of inventing a reply.
        return body
    body["nonce"] = secrets.token_urlsafe(24)
    body["ts"] = int(time.time() * 1000)
    canonical = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    body["hmac"] = hmac.new(key.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    return body

class AimoveAdapter:
    def __init__(self, base_url: str | None = None, timeout: float = 5.0):
        self.base = (base_url or FABRIC_BASE).rstrip("/")
        self.timeout = timeout

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, object]:
        url = f"{self.base}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={"content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode("utf-8", errors="replace") or "{}")
            except Exception:
                return e.code, {"error": str(e)}
        except Exception as e:
            return 0, {"error": str(e)}

    def health(self) -> dict:
        code, data = self._req("GET", "/status")
        if code != 200:
            return {"status": "offline", "error": OFFLINE_MSG, "http": code}
        agents = data.get("agents", []) if isinstance(data, dict) else []
        return {"status": "online", "agents": [{"name": a.get("name"), "state": a.get("state")} for a in agents],
                "agent_count": len(agents), "fabric": "up"}

    def submit(self, command: str, tags: list[str] | None = None) -> dict:
        tags = tags or ["scout"]
        body = _signed_task_body({"kind": "sh", "command": command}, tags)
        code, data = self._req("POST", "/tasks", body)
        if code != 201 or not isinstance(data, dict) or "id" not in data:
            return {"task_id": None, "state": "failed" if code else "offline", "error": data.get("error", OFFLINE_MSG) if isinstance(data, dict) else str(data), "offline": code == 0}
        return {"task_id": data["id"], "state": data.get("state", "queued"), "agent": data.get("agent"), "raw": data}

    def tasks(self) -> tuple[int, list]:
        code, data = self._req("GET", "/tasks")
        if code != 200:
            return code, []
        return code, data.get("tasks", []) if isinstance(data, dict) else []

    def task_status(self, task_id: str) -> dict | None:
        code, tasks = self.tasks()
        if code != 200:
            return None
        for t in tasks:
            if t.get("id") == task_id:
                out = ""
                try:
                    out = (t.get("result") or {}).get("output", "") or ""
                except Exception:
                    out = ""
                return {"task_id": task_id, "state": t.get("state", "unknown"), "agent": t.get("agent"),
                        "output": out[-8000:] if out else (t.get("result") or {}).get("output", "")[-8000:] if t.get("result") else "",
                        "ok": (t.get("result") or {}).get("ok") if t.get("result") else None}
        return {"task_id": task_id, "state": "not_found"}

    def cancel_note(self) -> str:
        return "Aimove Fabric has no cancel endpoint (only /tasks/{id}/retry); cancellation unavailable via adapter."
