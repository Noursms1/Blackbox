"""Durable job manager + SSE event bus (SQLite)."""
from __future__ import annotations
import asyncio
import json
import sqlite3
import threading
import time
import uuid
from collections import deque
from pathlib import Path

JOB_STATES = ("QUEUED", "STARTING", "RUNNING", "WAITING_FOR_APPROVAL", "TESTING", "PACKAGING", "UPLOADING", "VERIFYING", "COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT")
TERMINAL_JOB_STATES = {"COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT"}

class JobManager:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._queues: dict[str, list[asyncio.Queue]] = {}
        self._buffers: dict[str, deque] = {}
        self._procs: dict[str, asyncio.subprocess.Process] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._db()

    def _db(self) -> None:
        c = sqlite3.connect(str(self.db_path))
        c.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY, session_id TEXT, project_id TEXT,
            kind TEXT, command TEXT, cwd TEXT, status TEXT, exit_code INTEGER,
            started_at REAL, finished_at REAL, updated_at REAL,
            out_dir TEXT, temp_dir TEXT, checkpoint TEXT, aimove_task TEXT, detail TEXT
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, ts REAL, type TEXT, payload TEXT
        );
        CREATE TABLE IF NOT EXISTS changes (
            job_id TEXT, path TEXT, operation TEXT, prev_hash TEXT, new_hash TEXT, ts REAL,
            PRIMARY KEY (job_id, path)
        );
        CREATE TABLE IF NOT EXISTS approvals (
            approval_id TEXT PRIMARY KEY, job_id TEXT, action TEXT, payload TEXT, state TEXT, ts REAL
        );
        CREATE TABLE IF NOT EXISTS original_snapshots (
            job_id TEXT PRIMARY KEY, user_id INTEGER, organization_id TEXT, snapshot_dir TEXT, working_dir TEXT,
            status TEXT, created_at REAL, verified_at REAL
        );
        CREATE TABLE IF NOT EXISTS original_files (
            job_id TEXT, path TEXT, size INTEGER, sha256 TEXT, captured_at REAL,
            PRIMARY KEY (job_id, path)
        );
        """)
        c.commit()
        c.close()

    def _conn(self):
        return sqlite3.connect(str(self.db_path), check_same_thread=False)

    def create(self, kind: str, command: str, cwd: str, project_id: str,
               session_id: str = "default", out_dir: str = "", temp_dir: str = "", checkpoint: str = "",
               user_id: int | None = None, organization_id: str | None = None, engine_id: str = "",
               storage_destination: str = "", detail_extra: dict | None = None) -> dict:
        job_id = uuid.uuid4().hex[:12]
        now = time.time()
        detail = json.dumps(detail_extra or {})
        with self._lock:
            c = self._conn()
            c.execute("INSERT INTO jobs (job_id, session_id, project_id, kind, command, cwd, status, exit_code, started_at, finished_at, updated_at, out_dir, temp_dir, checkpoint, aimove_task, detail) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (job_id, session_id, project_id, kind, command, cwd, "QUEUED", None, now, None, now, out_dir, temp_dir, checkpoint, None, detail))
            # tenant columns (may not exist before SaaS migration; tolerate)
            try:
                c.execute("UPDATE jobs SET user_id=?, organization_id=?, engine_id=?, storage_destination=? WHERE job_id=?",
                          (user_id, organization_id, engine_id, storage_destination, job_id))
            except Exception:
                pass
            c.commit(); c.close()
        ev = self._save_event(job_id, "job_started", {"job_id": job_id, "kind": kind, "command": command[:500], "cwd": cwd})
        return {"job_id": job_id, "status": "QUEUED", "event_id": ev}

    def set_status(self, job_id: str, status: str, exit_code: int | None = None, detail: str = "", aimove_task: str | None = None) -> None:
        with self._lock:
            c = self._conn()
            if aimove_task:
                c.execute("UPDATE jobs SET status=?, exit_code=?, updated_at=?, detail=?, aimove_task=? WHERE job_id=?",
                          (status, exit_code, time.time(), detail, aimove_task, job_id))
            else:
                c.execute("UPDATE jobs SET status=?, exit_code=?, updated_at=?, detail=? WHERE job_id=?",
                          (status, exit_code, time.time(), detail, job_id))
            c.commit(); c.close()

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            c = self._conn(); c.row_factory = sqlite3.Row
            r = c.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone(); c.close()
        return dict(r) if r else None

    def list(self, limit: int = 50) -> list[dict]:
        with self._lock:
            c = self._conn(); c.row_factory = sqlite3.Row
            rows = c.execute("SELECT * FROM jobs ORDER BY started_at DESC LIMIT ?", (limit,)).fetchall(); c.close()
        return [dict(r) for r in rows]

    def _save_event(self, job_id: str, etype: str, payload: dict) -> int:
        ts = time.time()
        payload = dict(payload or {})
        payload.setdefault("job_id", job_id)
        payload.setdefault("ts", ts)
        with self._lock:
            c = self._conn()
            cur = c.execute("INSERT INTO events (job_id, ts, type, payload) VALUES (?,?,?,?)",
                            (job_id, ts, etype, json.dumps(payload)[:8000]))
            eid = cur.lastrowid; c.commit(); c.close()
        # bounded per-job buffer + fan-out
        with self._lock:
            q = self._buffers.setdefault(job_id, deque(maxlen=1000))
            q.append((eid, etype, payload))
            subs = list(self._queues.get(job_id, []))
        for queue in subs:
            try:
                queue.put_nowait((eid, etype, payload))
            except asyncio.QueueFull:
                pass
        return eid

    def events_since(self, job_id: str, after_id: int = 0, limit: int = 200) -> list[tuple[int, str, dict]]:
        with self._lock:
            c = self._conn()
            rows = c.execute("SELECT id, type, payload FROM events WHERE job_id=? AND id>? ORDER BY id LIMIT ?",
                             (job_id, after_id, limit)).fetchall(); c.close()
        out = []
        for eid, etype, payload in rows:
            try:
                data = json.loads(payload)
            except Exception:
                data = {"job_id": job_id, "raw": payload[:500]}
            out.append((eid, etype, data))
        return out

    def subscribe(self, job_id: str) -> asyncio.Queue:
        q = asyncio.Queue(maxsize=2000)
        with self._lock:
            self._queues.setdefault(job_id, []).append(q)
        return q

    def unsubscribe(self, job_id: str, q: asyncio.Queue) -> None:
        with self._lock:
            lst = self._queues.get(job_id, [])
            try:
                lst.remove(q)
            except ValueError:
                pass

    def register_proc(self, job_id: str, proc) -> None:
        with self._lock:
            self._procs[job_id] = proc

    def get_proc(self, job_id: str):
        with self._lock:
            return self._procs.get(job_id)

    def clear_proc(self, job_id: str) -> None:
        with self._lock:
            self._procs.pop(job_id, None)

    def cancel(self, job_id: str) -> bool:
        rec = self.get(job_id)
        if not rec or rec["status"] in TERMINAL_JOB_STATES:
            return False
        proc = self.get_proc(job_id)
        try:
            if proc is not None and proc.returncode is None:
                proc.terminate()
        except Exception:
            pass
        self.set_status(job_id, "CANCELLED", detail="cancel_requested")
        self._save_event(job_id, "error", {"job_id": job_id, "text": "CANCELLED by user"})
        self._save_event(job_id, "job_completed", {"job_id": job_id, "status": "CANCELLED", "exit_code": None})
        return True

    def record_change(self, job_id: str, path: str, operation: str, prev_hash: str, new_hash: str) -> None:
        with self._lock:
            c = self._conn()
            c.execute("INSERT OR REPLACE INTO changes VALUES (?,?,?,?,?,?)",
                      (job_id, path, operation, prev_hash, new_hash, time.time()))
            c.commit(); c.close()

    def changes(self, job_id: str) -> list[dict]:
        with self._lock:
            c = self._conn(); c.row_factory = sqlite3.Row
            rows = c.execute("SELECT * FROM changes WHERE job_id=? ORDER BY path", (job_id,)).fetchall(); c.close()
        return [dict(r) for r in rows]

    def add_approval(self, job_id: str, action: str, payload: dict) -> str:
        approval_id = uuid.uuid4().hex[:12]
        with self._lock:
            c = self._conn()
            c.execute("INSERT INTO approvals VALUES (?,?,?,?,?,?)",
                      (approval_id, job_id, action, json.dumps(payload)[:4000], "PENDING", time.time()))
            c.commit(); c.close()
        self._save_event(job_id, "approval_required", {"approval_id": approval_id, "action": action})
        return approval_id

    def resolve_approval(self, approval_id: str, state: str) -> bool:
        with self._lock:
            c = self._conn()
            r = c.execute("SELECT state FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
            if not r:
                c.close(); return False
            c.execute("UPDATE approvals SET state=? WHERE approval_id=?", (state, approval_id))
            c.commit(); c.close()
        return True

    def create_snapshot(self, job_id: str, snapshot_dir: str, working_dir: str, user_id: int | None = None, organization_id: str | None = None) -> None:
        with self._lock:
            c = self._conn()
            c.execute("INSERT OR REPLACE INTO original_snapshots (job_id, user_id, organization_id, snapshot_dir, working_dir, status, created_at) VALUES (?,?,?,?,?,?,?)",
                      (job_id, user_id, organization_id, snapshot_dir, working_dir, "CREATED", time.time()))
            c.commit(); c.close()

    def record_snapshot_file(self, job_id: str, path: str, size: int, sha256: str) -> None:
        with self._lock:
            c = self._conn()
            c.execute("INSERT OR REPLACE INTO original_files (job_id, path, size, sha256, captured_at) VALUES (?,?,?,?,?)",
                      (job_id, path, size, sha256, time.time()))
            c.commit(); c.close()

    def set_snapshot_verified(self, job_id: str, status: str) -> None:
        with self._lock:
            c = self._conn()
            c.execute("UPDATE original_snapshots SET status=?, verified_at=? WHERE job_id=?", (status, time.time(), job_id))
            c.commit(); c.close()

    def snapshot(self, job_id: str) -> dict | None:
        with self._lock:
            c = self._conn(); c.row_factory = sqlite3.Row
            r = c.execute("SELECT * FROM original_snapshots WHERE job_id=?", (job_id,)).fetchone(); c.close()
        return dict(r) if r else None

    def snapshot_files(self, job_id: str) -> list[dict]:
        with self._lock:
            c = self._conn(); c.row_factory = sqlite3.Row
            rows = c.execute("SELECT * FROM original_files WHERE job_id=? ORDER BY path", (job_id,)).fetchall(); c.close()
        return [dict(r) for r in rows]
