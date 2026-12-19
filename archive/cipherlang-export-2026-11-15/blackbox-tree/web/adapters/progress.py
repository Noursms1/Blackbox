"""Checkpoint progress adapter: {done,total} -> canonical progress."""
from __future__ import annotations
import json
import time
from pathlib import Path

def read_progress(checkpoint_path: str, job_id: str, started_at: float | None = None, job_status: str = "RUNNING") -> dict:
    base = {"job_id": job_id, "completed": 0, "total": 0, "percentage": None,
            "current_file": None, "status": job_status, "updated_at": None, "source": "checkpoint.json"}
    if not checkpoint_path:
        return {**base, "status": "UNKNOWN", "missing": True}
    p = Path(checkpoint_path)
    if not p.exists():
        return {**base, "status": "UNKNOWN", "missing": True}
    try:
        mtime = p.stat().st_mtime
        if started_at and mtime < started_at - 1.0:
            return {**base, "status": "UNKNOWN", "stale": True, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(mtime))}
        data = json.loads(p.read_text(encoding="utf-8"))
        done = int(data.get("done", 0))
        total = int(data.get("total", 0))
        pct = round(100 * done / total, 1) if total > 0 else (100.0 if done == 0 and job_status == "COMPLETED" else None)
        if job_status in ("COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT"):
            status = job_status
        else:
            status = "UNKNOWN" if total == 0 else job_status
        return {"job_id": job_id, "completed": done, "total": total, "percentage": pct,
                "current_file": data.get("current_file"), "status": status,
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(mtime)), "source": "checkpoint.json"}
    except Exception as e:
        return {**base, "status": "UNKNOWN", "malformed": str(e)[:200]}
