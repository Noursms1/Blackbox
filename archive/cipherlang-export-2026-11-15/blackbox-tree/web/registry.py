"""Unified Project Registry — verified health, not config alone."""
import json
import time
import urllib.request
from pathlib import Path

def _http_get(url: str, timeout: int = 3) -> tuple[int, object]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read()[:4000]
    except Exception as e:
        return 0, str(e)[:200]

ENGINES = [
    {"engine_id": "blackbox", "project_name": "BLACKBOX", "repository": "/root/projects/Blackbox", "engine_type": "engineering",
     "endpoint": "/api/health", "capabilities": ["modernize", "scan", "sse", "terminal_stream", "progress"]},
    {"engine_id": "aimove", "project_name": "AIMOVE", "repository": "/root/projects/Aimove", "engine_type": "orchestration",
     "endpoint": "http://127.0.0.1:4747/status", "capabilities": ["submit", "tasks", "status", "provision"]},
    {"engine_id": "sovereign", "project_name": "SOVEREIGN", "repository": "/root/sovereign", "engine_type": "knowledge-audit",
     "endpoint": "file:///root/sovereign/knowledge", "capabilities": ["knowledge", "audit", "audit-log"]},
    {"engine_id": "nexus", "project_name": "NEXUS_REFORGE", "repository": "/root/projects/NEXUS_REFORGE", "engine_type": "transformation",
     "endpoint": "http://127.0.0.1:8000/health", "capabilities": ["transform", "build"]},
]

def fingerprint_repo(path: str) -> str:
    try:
        import subprocess
        out = subprocess.run(["git", "-C", path, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=3)
        return (out.stdout or "").strip() or "unknown"
    except Exception:
        return "unknown"

def verify_engines(aimove_base: str = "http://127.0.0.1:4747", nexus_base: str = "http://127.0.0.1:8000", sovereign_root: str = "/root/sovereign") -> list[dict]:
    now = time.time()
    out = []
    # blackbox = this service
    out.append({"engine_id": "blackbox", "project_name": "BLACKBOX", "repository": "/root/projects/Blackbox",
                "engine_type": "engineering", "engine_version": fingerprint_repo("/root/projects/Blackbox"),
                "api_endpoint": "/api/health", "capabilities": ["modernize", "scan", "sse", "terminal_stream", "progress"],
                "health_status": "HEALTHY", "integration_status": "VERIFIED", "last_verified_at": now})
    code, _ = _http_get(f"{aimove_base.rstrip('/')}/status")
    out.append({"engine_id": "aimove", "project_name": "AIMOVE", "repository": "/root/projects/Aimove",
                "engine_type": "orchestration", "engine_version": fingerprint_repo("/root/projects/Aimove"),
                "api_endpoint": f"{aimove_base}/status", "capabilities": ["submit", "tasks", "status", "provision"],
                "health_status": "HEALTHY" if code == 200 else "OFFLINE",
                "integration_status": "VERIFIED" if code == 200 else "OFFLINE", "last_verified_at": now})
    known = Path(sovereign_root) / "knowledge" / "repos_cache.json"
    sk = "HEALTHY" if known.exists() else "CONFIGURED"
    out.append({"engine_id": "sovereign", "project_name": "SOVEREIGN", "repository": sovereign_root,
                "engine_type": "knowledge-audit", "engine_version": fingerprint_repo(sovereign_root),
                "api_endpoint": "filesystem", "capabilities": ["knowledge", "audit", "audit-log"],
                "health_status": sk, "integration_status": "VERIFIED" if known.exists() else "CONFIGURED", "last_verified_at": now})
    code, _ = _http_get(f"{nexus_base.rstrip('/')}/health")
    out.append({"engine_id": "nexus", "project_name": "NEXUS_REFORGE", "repository": "/root/projects/NEXUS_REFORGE",
                "engine_type": "transformation", "engine_version": fingerprint_repo("/root/projects/NEXUS_REFORGE"),
                "api_endpoint": f"{nexus_base}/health", "capabilities": ["transform", "build"],
                "health_status": "HEALTHY" if code == 200 else "OFFLINE",
                "integration_status": "VERIFIED" if code == 200 else "OFFLINE", "last_verified_at": now})
    return out

def sync_registry(db, aimove_base: str, nexus_base: str, sovereign_root: str) -> list[dict]:
    rows = verify_engines(aimove_base, nexus_base, sovereign_root)
    for r in rows:
        db.execute("INSERT OR REPLACE INTO engine_registry (engine_id, project_name, repository, engine_type, engine_version, api_endpoint, capabilities, health_status, integration_status, permissions, supported_operations, last_verified_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (r["engine_id"], r["project_name"], r["repository"], r["engine_type"], r["engine_version"], r["api_endpoint"],
                    json.dumps(r["capabilities"]), r["health_status"], r["integration_status"], "{}", json.dumps(r["capabilities"]), r["last_verified_at"]))
    return rows
