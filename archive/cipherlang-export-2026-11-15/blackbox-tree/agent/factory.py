"""Owner Factory — isolated tool creation inside agent/workspace/ ONLY.
Owner can create/edit/test tools here. Never writes to Blackbox sources outside workspace.
"""
import hashlib
import json
import pathlib
import shutil
import time

_WORKSPACE = pathlib.Path(__file__).resolve().parent / "workspace"
_BLACKBOX = pathlib.Path(__file__).resolve().parent.parent.parent
# absolute workspace path check (single canonical)
def _safe_workspace(rel: str) -> pathlib.Path | None:
    rel = (rel or "").replace("\\", "/").lstrip("/")
    target = (_WORKSPACE / rel).resolve()
    try:
        target.relative_to(_WORKSPACE.resolve())
        return target
    except ValueError:
        return None

def _is_protected(p: pathlib.Path) -> bool:
    # never allow writes outside workspace (Blackbox root, web/, .env, etc.)
    try:
        p.resolve().relative_to(_WORKSPACE.resolve())
        return False
    except ValueError:
        return True

def create_tool(name: str, files: dict[str, str], deps: list[str] = None) -> dict:
    """Create tool under workspace/tools/<safe_name>/. Owner-authorized only (caller checks session)."""
    if not name or not (name.replace("-", "").replace("_", "").isalnum()):
        return {"ok": False, "error": "invalid name"}
    dest = _WORKSPACE / "tools" / name
    if dest.exists():
        return {"ok": False, "error": "exists"}
    dest.mkdir(parents=True)
    manifest = {"name": name, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"), "files": {}, "deps": deps or []}
    for rel, content in files.items():
        p = _safe_workspace(f"tools/{name}/{rel}")
        if p is None:
            return {"ok": False, "error": f"traversal {rel}"}
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        manifest["files"][rel] = hashlib.sha256(content.encode()).hexdigest()
    mp = _WORKSPACE / "manifests" / f"{name}.json"
    mp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {"ok": True, "manifest": manifest}

def run_tool(name: str) -> dict:
    """Run tool isolated (no Blackbox imports allowed by directory separation); subprocess with timeout."""
    import subprocess
    entry = _WORKSPACE / "tools" / name / "main.py"
    if not entry.exists():
        return {"ok": False, "error": "no main.py"}
    try:
        r = subprocess.run(["python3", str(entry)], capture_output=True, text=True, timeout=10, cwd=str(entry.parent))
        return {"ok": r.returncode == 0, "stdout": r.stdout[:2000], "stderr": r.stderr[:2000], "exit": r.returncode}
    except Exception as e:
        return {"ok": False, "error": str(e)[:500]}
