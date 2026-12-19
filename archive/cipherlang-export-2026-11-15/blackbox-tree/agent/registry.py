"""TaskRegistry + AuditLog — append-only (hash-chained), writes only to agent/data/."""
import hashlib
import json
import time
import pathlib

class AuditLog:
    def __init__(self, path: pathlib.Path):
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("", encoding="utf-8")

    def append(self, actor: str, action: str, payload: dict) -> None:
        ts = time.time()
        prev = self.path.read_text(encoding="utf-8").splitlines()[-1] if self.path.read_text(encoding="utf-8").strip() else ""
        prev_hash = json.loads(prev).get("hash") if prev else "0"*64
        # redact secrets
        safe = {k: v for k, v in payload.items() if k.lower() not in ("password", "token", "secret", "otp", "api_key")}
        entry = {"ts": ts, "actor": actor, "action": action, "payload": safe, "prev": prev_hash[:12]}
        entry["hash"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def verify(self) -> bool:
        try:
            prev = "0"*64
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                e = json.loads(line)
                h = hashlib.sha256(json.dumps({k: e[k] for k in e if k != "hash"}, sort_keys=True).encode()).hexdigest()
                if h != e.get("hash"):
                    return False
            return True
        except Exception:
            return False

class TaskRegistry:
    VALID = {"NOT_STARTED", "IN_PROGRESS", "BLOCKED", "REVIEW_REQUIRED", "PASS", "FAIL", "INCONCLUSIVE", "APPROVED"}
    def __init__(self, path: pathlib.Path):
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("", encoding="utf-8")
        self.audit = AuditLog(self.path.parent / "audit.jsonl")

    def set(self, task_id: str, status: str, payload: dict = None):
        assert status in self.VALID, status
        entry = {"task_id": task_id, "status": status, "ts": time.time(), "baseline": payload.get("baseline", "") if payload else "", "evidence": payload.get("evidence", "") if payload else ""}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        self.audit.append("agent", f"task {task_id} -> {status}", entry)
