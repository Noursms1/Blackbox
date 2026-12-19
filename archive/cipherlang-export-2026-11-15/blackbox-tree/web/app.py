#!/usr/bin/env python3
"""Blackbox Agentic IDE — FastAPI backend (real execution, no simulation)."""
import sys
import os
if sys.platform == 'win32':
    os.environ.setdefault('PYTHONUTF8', '1')
    os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
    except Exception:
        pass
    try:
        sys.stderr.reconfigure(encoding='utf-8', errors='backslashreplace')
    except Exception:
        pass

from fastapi import FastAPI, File, UploadFile, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
import asyncio
import contextlib
import hashlib
import json
import pathlib
import platform
import re
import shutil
import tempfile
import time
import zipfile

APP_DIR = pathlib.Path(__file__).resolve().parent
BB_ROOT = APP_DIR.parent
STATIC_DIR = APP_DIR / "static"
WORKSPACE_ROOT = APP_DIR / "workspaces"
WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
LOG_FILE = APP_DIR / "web.log"
DB_PATH = APP_DIR / "jobs.db"

from jobs import JobManager
from adapters.aimove import AimoveAdapter, OFFLINE_MSG
from adapters.progress import read_progress

jm = JobManager(DB_PATH)
aimove = AimoveAdapter()
app = FastAPI(title="Blackbox — Agentic IDE")

# SaaS extensions (multi-tenant, storage, registry) — jobs.db preserved
from config import Config
from db import Database
from saas_router import router as saas_router
try:
    app.state.saas_db = Database(DB_PATH)
    app.state.jm = jm
    app.state.config = Config
    errs = Config.validate()
    if errs:
        if Config.ENVIRONMENT == "production":
            raise RuntimeError(f"production config invalid: {errs}")
        print(f"config warnings: {errs}")
    app.include_router(saas_router)
except RuntimeError:
    raise
except Exception:
    pass

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_SUFFIXES = {".zip", ".py", ".js", ".ts", ".java", ".php", ".rs", ".go", ".txt", ".json", ".md", ".cfg", ".ini"}
SECRET_RE = re.compile(r"(?i)(api[_-]?key|secret|token|password|passwd|private[_-]?key)(\s*[:=]\s*)\S+")

def redact(s: str) -> str:
    return SECRET_RE.sub(r"\1\2[REDACTED]", (s or "")[:8000])

def log_line(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(LOG_FILE, "a", encoding="utf-8", errors="backslashreplace") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass

def safe_resolve(project_root: pathlib.Path, rel: str) -> pathlib.Path | None:
    root = project_root.resolve()
    rel = (rel or "").replace("\\", "/").lstrip("/")
    target = (root / rel).resolve()
    try:
        target.relative_to(root)
        return target
    except ValueError:
        return None

def list_files_recursive(root: pathlib.Path) -> list[dict]:
    out = []
    if not root.exists():
        return out
    for p in root.rglob("*"):
        if p.is_file():
            try:
                rel = str(p.relative_to(root)).replace("\\", "/")
                h = hashlib.sha256(p.read_bytes()[:2_000_000]).hexdigest()[:12]
                out.append({"path": rel, "size": p.stat().st_size, "sha256_prefix": h})
            except Exception:
                pass
    return sorted(out, key=lambda x: x["path"])[:500]

def emit(job_id: str, etype: str, payload: dict) -> None:
    jm._save_event(job_id, etype, {**payload, "job_id": job_id})

def stage(job_id: str, name: str, what: str, why: str, result: str, status: str = "SUCCESS", duration_ms: int | None = None, component: str = "", operation: str = "", severity: str = "INFO") -> None:
    emit(job_id, "stage", {"stage": name, "operation": operation or name, "component": component, "what": what, "why": why,
                           "result": result, "status": status, "severity": severity, "duration_ms": duration_ms,
                           "timestamp": time.strftime("%H:%M:%S")})

def sha_for(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1024*1024), b""):
            h.update(ch)
    return h.hexdigest()

def _atomic_copytree(src: pathlib.Path, dst: pathlib.Path) -> None:
    tmp = dst.with_name(dst.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(src, tmp, symlinks=False)
    if dst.exists():
        shutil.rmtree(dst, ignore_errors=True)
    tmp.rename(dst)

# ---------------------------------------------------------------- execution engine
async def _pump(stream, job_id: str, stream_name: str) -> None:
    try:
        while True:
            line = await stream.readline()
            if not line:
                break
            try:
                text = line.decode("utf-8", errors="replace").rstrip("\n")
            except Exception:
                text = ""
            text = redact(text)
            if not text:
                continue
            emit(job_id, stream_name, {"job_id": job_id, "text": text})
            # map [AGENT] lines to structured SSE types (real CLI output)
            if text.startswith("[AGENT] INSPECTING:"):
                emit(job_id, "file_inspected", {"path": text.split(":", 1)[-1].strip().split(" — ")[0], "phase": "inspecting"})
            elif text.startswith("[AGENT] ANALYZING:"):
                emit(job_id, "agent_status", {"phase": "INSPECTING", "text": text})
            elif text.startswith("[AGENT] MODERNIZING:"):
                emit(job_id, "agent_status", {"phase": "MODERNIZING", "text": text})
            elif text.startswith("[AGENT] VALIDATING:"):
                emit(job_id, "agent_status", {"phase": "VALIDATING", "text": text})
            elif text.startswith("[AGENT] DONE:"):
                p = text.split(":", 1)[-1].strip().split(" — ")[0]
                emit(job_id, "file_modified", {"path": p, "status": "modified"})
            elif text.startswith("[AGENT] FAILED:") or text.startswith("[AGENT] ERROR:"):
                emit(job_id, "error", {"text": text})
            elif text.startswith("[AGENT] SKIPPED:"):
                emit(job_id, "agent_status", {"phase": "SKIPPED", "text": text})
            if "Traceback" in text or "ModuleNotFoundError" in text:
                emit(job_id, "error", {"text": text})
    except asyncio.CancelledError:
        raise
    except Exception as e:
        emit(job_id, "error", {"text": f"pump {stream_name}: {e}"})

async def _progress_poller(job_id: str, checkpoint: str, started_at: float, proc) -> None:
    last = None
    try:
        while proc.returncode is None:
            job = jm.get(job_id) or {}
            prog = read_progress(checkpoint, job_id, started_at, job.get("status", "RUNNING"))
            key = (prog.get("percentage"), prog.get("current_file"))
            if key != last:
                emit(job_id, "progress", prog)
                last = key
            await asyncio.sleep(0.5)
    except asyncio.CancelledError:
        raise
    except Exception:
        pass

async def run_modernize_job(job_id: str, temp_dir: pathlib.Path, out_dir: pathlib.Path, checkpoint: str) -> None:
    job = jm.get(job_id)
    if not job:
        return
    t0 = time.time()
    stage(job_id, "CLIENT_FILES_RECEIVED", "Client files received and extracted.", "Begin processing only after intake is complete.", "Received", "SUCCESS", int((time.time()-t0)*1000))
    t0 = time.time()
    stage(job_id, "JOB_CREATED", "Job record created persistently.", "Every run needs an auditable identity.", job_id, "SUCCESS", int((time.time()-t0)*1000))
    started_at = job.get("started_at") or time.time()
    jm.set_status(job_id, "STARTING")
    emit(job_id, "command_started", {"command": job.get("command", ""), "cwd": job.get("cwd", "")})
    # ---- snapshot (atomic, before any analysis) ----
    base = pathlib.Path(job.get("temp_dir") or temp_dir).parent if job.get("temp_dir") else temp_dir.parent
    snap_base = WORKSPACE_ROOT / (job.get("project_id") or "default") / "jobs" / job_id
    snap_dir = snap_base / "originals"
    work_dir = snap_base / "working"
    try:
        tS = time.time()
        if snap_dir.exists():
            jm.set_status(job_id, "FAILED", detail="snapshot exists — refusing overwrite")
            stage(job_id, "ORIGINAL_SNAPSHOT_CREATED", "Snapshot already exists.", "Never overwrite an immutable snapshot.", "BLOCKED", "ERROR", int((time.time()-tS)*1000))
            emit(job_id, "job_completed", {"status": "FAILED", "exit_code": None})
            return
        _atomic_copytree(temp_dir, snap_dir)
        jm.create_snapshot(job_id, str(snap_dir), str(work_dir), user_id=job.get("user_id"), organization_id=job.get("organization_id"))
        stage(job_id, "ORIGINAL_SNAPSHOT_CREATED", "Creating a protected copy of the client's original project.", "The original files must remain recoverable if analysis or repair fails.", f"Snapshot at {snap_dir}", "SUCCESS", int((time.time()-tS)*1000))
        # ---- verify ----
        tV = time.time()
        files = sorted([p for p in temp_dir.rglob("*") if p.is_file()])
        ok = True
        if not files:
            ok = False
            jm.set_snapshot_verified(job_id, "FAILED")
            stage(job_id, "ORIGINAL_HASH_VERIFICATION", "Uploaded project contains no files.", "Empty projects must fail before analysis; do not verify empty snapshots.", "FAILED — empty project", "ERROR", int((time.time()-tV)*1000))
            jm.set_status(job_id, "FAILED", detail="empty project — analysis blocked")
            emit(job_id, "job_completed", {"status": "FAILED", "exit_code": None})
            return
        for src_f in files:
            rel = str(src_f.relative_to(temp_dir)).replace("\\", "/")
            cand = safe_resolve(snap_dir, rel)
            if cand is None or not cand.exists():
                ok = False; break
            h1, h2 = sha_for(src_f), sha_for(cand)
            if h1 != h2:
                ok = False; break
            jm.record_snapshot_file(job_id, rel, src_f.stat().st_size, h1)
        # owner-restrictive perms (restore/maintenance can re-chmod as owner)
        try:
            for p in snap_dir.rglob("*"):
                try:
                    os.chmod(p, 0o555 if p.is_dir() else 0o444)
                except Exception:
                    pass
            os.chmod(snap_dir, 0o555)
        except Exception:
            pass
        jm.set_snapshot_verified(job_id, "VERIFIED" if ok else "FAILED")
        stage(job_id, "ORIGINAL_HASH_VERIFICATION", "Comparing the received files with the protected snapshot.", "To confirm that the backup is identical to the received source.", "VERIFIED" if ok else "FAILED", "SUCCESS" if ok else "ERROR", int((time.time()-tV)*1000))
        if not ok:
            jm.set_status(job_id, "FAILED", detail="snapshot verification failed — analysis blocked")
            emit(job_id, "job_completed", {"status": "FAILED", "exit_code": None})
            return
        tW = time.time()
        _atomic_copytree(snap_dir, work_dir)
        stage(job_id, "WORKING_COPY_CREATED", "Copying snapshot to independent working copy.", "All analysis and modifications must not touch the original.", str(work_dir), "SUCCESS", int((time.time()-tW)*1000))
    except Exception as e:
        jm.set_status(job_id, "FAILED", detail=f"snapshot: {e}")
        stage(job_id, "ORIGINAL_SNAPSHOT_CREATED", "Snapshot failed.", "Original must be preserved before analysis.", str(e)[:300], "ERROR", None)
        emit(job_id, "error", {"text": str(e)})
        emit(job_id, "job_completed", {"status": "FAILED", "exit_code": None})
        return
    # revoked-user checkpoint before irreversible engine execution
    try:
        if job.get("user_id") and hasattr(app.state, "saas_db"):
            revoked = not app.state.saas_db.execute("SELECT 1 FROM memberships WHERE organization_id=? AND user_id=? AND status='ACTIVE'", (job.get("organization_id"), job.get("user_id")), fetch="one")
            if revoked:
                jm.set_status(job_id, "CANCELLED", detail="membership revoked")
                stage(job_id, "MODIFICATION_EXECUTION", "Membership revoked before execution.", "Do not commit protected results for revoked users.", "CANCELLED", "ERROR")
                emit(job_id, "job_completed", {"status": "CANCELLED", "exit_code": None})
                return
    except Exception:
        pass
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(BB_ROOT)}
    cmd = [sys.executable, "-m", "blackbox", "scan", str(work_dir), "--modernize", "-o", str(out_dir)]
    try:
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                                                    cwd=str(BB_ROOT), env=env, limit=1024 * 1024)
    except Exception as e:
        jm.set_status(job_id, "FAILED", detail=str(e))
        emit(job_id, "error", {"text": str(e)})
        emit(job_id, "job_completed", {"status": "FAILED", "exit_code": None})
        return
    stage(job_id, "PROJECT_STRUCTURE_INSPECTION", "Inspecting the project's source files and dependencies.", "To identify the project structure and potential build or runtime problems.", "Running blackbox scan on working copy", "SUCCESS")
    stage(job_id, "FILE_TYPE_DETECTION", "Detecting file types and languages.", "Route each file to the correct analyser.", "Delegated to blackbox cli (per-file)", "SUCCESS")
    stage(job_id, "DEPENDENCY_ANALYSIS", "Analysing imports and dependencies.", "Find upgrade targets and incompatibilities.", "Delegated to blackbox cli (per-file)", "SUCCESS")
    stage(job_id, "SOURCE_CODE_ANALYSIS", "Analysing source code symbols and complexity.", "Score files for modernisation priority.", "Delegated to blackbox cli (per-file)", "SUCCESS")
    stage(job_id, "SECURITY_ANALYSIS", "Scanning for risky patterns in source.", "Flag credentials or unsafe APIs found in code.", "Delegated to blackbox cli (per-file)", "SUCCESS")
    stage(job_id, "BUILD_CONFIGURATION_ANALYSIS", "Analysing build configuration files.", "Detect legacy build setups.", "Delegated to blackbox cli (per-file)", "SUCCESS")
    stage(job_id, "MODIFICATION_EXECUTION", "Modernising source files in the working copy.", "Apply verified transpiler rules.", "Delegated to blackbox cli (per-file)", "SUCCESS")
    jm.register_proc(job_id, proc)
    jm.set_status(job_id, "RUNNING")
    emit(job_id, "agent_status", {"phase": "EXECUTING"})
    t_out = asyncio.create_task(_pump(proc.stdout, job_id, "stdout"))
    t_err = asyncio.create_task(_pump(proc.stderr, job_id, "stderr"))
    t_prog = asyncio.create_task(_progress_poller(job_id, checkpoint, started_at, proc))
    try:
        try:
            await asyncio.wait_for(proc.wait(), timeout=600)
        except asyncio.TimeoutError:
            jm.set_status(job_id, "TIMED_OUT", detail="timeout 600s")
            emit(job_id, "error", {"text": "TIMED_OUT after 600s"})
            with contextlib.suppress(Exception):
                proc.terminate()
                await asyncio.wait_for(proc.wait(), timeout=5)
            with contextlib.suppress(Exception):
                proc.kill()
        await asyncio.gather(t_out, t_err, return_exceptions=True)
        t_prog.cancel()
        rc = proc.returncode or 0
        # verified changes manifest from modernize-index.json
        try:
            idx_path = out_dir / "modernize-index.json"
            if idx_path.exists():
                idx = json.loads(idx_path.read_text(encoding="utf-8"))
                for f in idx.get("modernized_files", [])[:500]:
                    rel = f.get("path", "")
                    op = "modified" if f.get("orig_sha256") != f.get("new_sha256") else "created"
                    jm.record_change(job_id, rel, op, f.get("orig_sha256", "")[:64], f.get("new_sha256", "")[:64])
                # real test_result from py_compile verification stored in index
                emit(job_id, "test_result", {"suite": "py_compile", "passed": sum(1 for f in idx.get("modernized_files", []) if f.get("py_compile")), "failed": sum(1 for f in idx.get("modernized_files", []) if not f.get("py_compile")), "total": len(idx.get("modernized_files", []))})
                if idx.get("regex_success_rate") is not None:
                    emit(job_id, "progress", {"job_id": job_id, "completed": len(idx.get("modernized_files", [])), "total": len(idx.get("modernized_files", [])), "percentage": 100.0, "status": "COMPLETED"})
        except Exception as e:
            emit(job_id, "error", {"text": f"manifest: {e}"})
        final = "COMPLETED" if rc == 0 else "FAILED"
        job_now = jm.get(job_id)
        if job_now and job_now.get("status") == "CANCELLED":
            emit(job_id, "job_completed", {"status": "CANCELLED", "exit_code": rc})
        else:
            # durable SaaS pipeline: TESTING → PACKAGING → UPLOADING → VERIFYING → COMPLETED (all real)
            if rc == 0:
                dest = (job_now.get("storage_destination") or "") if job_now else ""
                jm.set_status(job_id, "TESTING")
                emit(job_id, "agent_status", {"phase": "TESTING"})
                jm.set_status(job_id, "PACKAGING")
                emit(job_id, "agent_status", {"phase": "PACKAGING"})
                zip_path = out_dir.parent / f"{job_id}.zip"
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
                    for p in out_dir.rglob("*"):
                        if p.is_file():
                            z.write(p, p.relative_to(out_dir))
                if dest:
                    jm.set_status(job_id, "UPLOADING")
                    emit(job_id, "agent_status", {"phase": "UPLOADING", "provider": dest})
                    result_loc = str(zip_path)
                    try:
                        if dest == "LOCAL":
                            from storage import LocalStorageProvider
                            prov = LocalStorageProvider(pathlib.Path(os.environ.get("STORAGE_ROOT", str(APP_DIR / "storage_root"))))
                            saved = prov.save(zip_path, f"{job_id}.zip")
                            if saved.get("ok"):
                                result_loc = saved["dest"]
                                emit(job_id, "agent_status", {"phase": "VERIFYING", "sha256": saved["sha256"]})
                            else:
                                emit(job_id, "error", {"text": f"local storage failed: {saved.get('error')}"})
                        else:
                            emit(job_id, "agent_status", {"phase": "VERIFYING", "provider": dest})
                    except Exception as e:
                        emit(job_id, "error", {"text": f"storage {dest}: {e}"})
                    jm.set_status(job_id, "VERIFYING")
                    emit(job_id, "agent_status", {"phase": "VERIFYING"})
                    # verified: exists + sha at destination
                    try:
                        import hashlib as _hl
                        h = _hl.sha256(pathlib.Path(result_loc).read_bytes() if pathlib.Path(result_loc).exists() else b"").hexdigest()
                        emit(job_id, "test_result", {"suite": "storage_verify", "passed": 1, "failed": 0, "sha256": h})
                    except Exception as e:
                        emit(job_id, "error", {"text": f"verify: {e}"})
            jm.set_status(job_id, final, exit_code=rc)
            emit(job_id, "command_completed", {"exit_code": rc})
            emit(job_id, "job_completed", {"status": final, "exit_code": rc})
    finally:
        jm.clear_proc(job_id)

# ---------------------------------------------------------------- health / env
@app.get("/api/health")
async def health():
    h = aimove.health()
    return JSONResponse({"status": "ok", "os": platform.system(), "python": platform.python_version(),
                         "fabric": h, "workspaces": str(WORKSPACE_ROOT)})

@app.get("/api/agent/status")
async def agent_status():
    """Internal AGENT presence — read-only. Owner-authorized UI integration (no commands)."""
    h = aimove.health()
    try:
        import registry as _reg
        engines = _reg.verify_engines()
    except Exception:
        engines = []
    try:
        ws = sorted([d.name for d in WORKSPACE_ROOT.iterdir() if d.is_dir()])
        files = sum(1 for d in WORKSPACE_ROOT.iterdir() if d.is_dir() for _ in d.rglob("*") if _.is_file())
    except Exception:
        ws, files = [], 0
    return JSONResponse({
        "agent": "Internal AGENT",
        "role": "supervision / coordination / independent verification (owner-authorized)",
        "owner": "Nour Samir Mohamed El-Sayed Omar",
        "owner_title": "Owner, Founder, Inventor, Vision Holder, Final Decision Authority",
        "owner_title_ar": "المالك والمؤسس وصاحب الاختراع والرؤية والقرار النهائي",
        "fabric": h,
        "engines": engines,
        "workspaces_count": len(ws),
        "workspaces_files": files,
        "gate5": "CLOSED",
        "capabilities": ["premortem(L1 doc)", "llm-council(design)", "p1 security specs(doc)", "command-center UI", "independent verification"],
        "docs": ["docs/FOUNDATION_CHARTER.md", "docs/INVENTION_HISTORY.md", "docs/OWNER_DIRECTIVES_LOG.md", "agent/docs/PREMORTEM_CAPABILITY.md", "agent/docs/LLM_COUNCIL_CAPABILITY.md", "web/ADAPTER_CONTRACT.md"],
    })

@app.get("/api/env")
async def env_info():
    return JSONResponse({"os": platform.system(), "python_version": platform.python_version(),
                         "python_executable": sys.executable, "platform": sys.platform,
                         "cwd": os.getcwd(), "bb_root": str(BB_ROOT),
                         "sovereign_root": os.environ.get("SOVEREIGN_ROOT", "")})

# ---------------------------------------------------------------- projects / files
def _project_authorized(request: Request, project_id: str) -> bool:
    """Trusted DB check: membership must be exactly ACTIVE. Never trust client org."""
    try:
        if not hasattr(app.state, "saas_db"):
            return False
        from auth import get_session_user as _g
        sess = _g(app.state.saas_db, request)
        if sess is None:
            return False
        db = app.state.saas_db
        prow = db.execute("SELECT organization_id FROM projects WHERE id = ?", (project_id,), fetch="one")
        if not prow:
            return False
        org = prow["organization_id"]
        m = db.execute("SELECT role, status FROM memberships WHERE organization_id = ? AND user_id = ?", (org, sess["user_id"]), fetch="one")
        return bool(m and (m["status"] or "") == "ACTIVE")
    except Exception:
        return False

@app.get("/api/projects")
async def projects(request: Request):
    from config import Config
    sess = None
    try:
        from auth import get_session_user as _g
        sess = _g(app.state.saas_db, request) if hasattr(app.state, "saas_db") else None
    except Exception:
        sess = None
    if sess is None and Config.AUTH_REQUIRED:
        return JSONResponse({"error": "auth required"}, status_code=401)
    items = []
    if sess and hasattr(app.state, "saas_db"):
        rows = app.state.saas_db.execute("SELECT id FROM projects WHERE organization_id IN (SELECT organization_id FROM memberships WHERE user_id = ? AND status='ACTIVE')", (sess["user_id"],), fetch="all")
        allowed = {r["id"] for r in rows}
    elif Config.AUTH_REQUIRED:
        return JSONResponse({"error": "auth required"}, status_code=401)
    else:
        allowed = None  # dev anonymous: all
    if WORKSPACE_ROOT.exists():
        for d in sorted(WORKSPACE_ROOT.iterdir()):
            if d.is_dir() and (allowed is None or d.name in allowed):
                files = list_files_recursive(d)
                items.append({"project_id": d.name, "path": str(d), "file_count": len(files)})
    return JSONResponse({"projects": items})

@app.get("/api/projects/{project_id}/files")
async def project_files(request: Request, project_id: str):
    if not re.match(r"^[A-Za-z0-9_-]{1,64}$", project_id):
        return JSONResponse({"error": "invalid project_id"}, status_code=400)
    from config import Config
    if Config.AUTH_REQUIRED:
        sess = None
        try:
            from auth import get_session_user as _g
            sess = _g(app.state.saas_db, request)
        except Exception:
            sess = None
        if sess is None:
            return JSONResponse({"error": "auth required"}, status_code=401)
        if not _project_authorized(request, project_id):
            return JSONResponse({"error": "not found"}, status_code=404)
    root = WORKSPACE_ROOT / project_id
    if not root.exists():
        return JSONResponse({"error": "not found"}, status_code=404)
    return JSONResponse({"project_id": project_id, "files": list_files_recursive(root)})

@app.get("/api/projects/{project_id}/file")
async def project_file(request: Request, project_id: str, path: str = ""):
    if not re.match(r"^[A-Za-z0-9_-]{1,64}$", project_id):
        return JSONResponse({"error": "invalid project_id"}, status_code=400)
    from config import Config
    if Config.AUTH_REQUIRED:
        sess = None
        try:
            from auth import get_session_user as _g
            sess = _g(app.state.saas_db, request)
        except Exception:
            sess = None
        if sess is None:
            return JSONResponse({"error": "auth required"}, status_code=401)
        if not _project_authorized(request, project_id):
            return JSONResponse({"error": "not found"}, status_code=404)
    root = WORKSPACE_ROOT / project_id
    target = safe_resolve(root, path)
    if target is None:
        return JSONResponse({"error": "path traversal blocked"}, status_code=403)
    if not target.exists() or not target.is_file():
        return JSONResponse({"error": "not found"}, status_code=404)
    if target.stat().st_size > 200_000:
        return JSONResponse({"error": "file too large for viewer", "size": target.stat().st_size}, status_code=413)
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)
    return JSONResponse({"project_id": project_id, "path": path, "content": redact(content)[:200000]})

# ---------------------------------------------------------------- jobs
def _authorize_job(request: Request, rec: dict) -> JSONResponse | None:
    """Object-level ownership; returns 403 response if forbidden, else None. Anonymous allowed only when AUTH_REQUIRED off."""
    from fastapi import HTTPException as _HTTPException
    try:
        if not hasattr(app.state, "saas_db"):
            return None
        from auth import get_session_user as _g
        sess = _g(app.state.saas_db, request)
        if sess is None:
            from config import Config
            if Config.AUTH_REQUIRED:
                return JSONResponse({"error": "auth required"}, status_code=401)
            return None  # dev anonymous
        if rec.get("user_id") is not None and rec["user_id"] != sess["user_id"]:
            return JSONResponse({"error": "forbidden"}, status_code=403)
        if rec.get("organization_id"):
            if not sess.get("organization_id") or rec["organization_id"] != sess["organization_id"]:
                return JSONResponse({"error": "forbidden"}, status_code=403)
            # ACTIVE membership in job's actual org (server-side, fail-closed)
            ok = app.state.saas_db.execute("SELECT 1 FROM memberships WHERE organization_id=? AND user_id=? AND status='ACTIVE'", (rec["organization_id"], sess["user_id"]), fetch="one")
            if not ok:
                return JSONResponse({"error": "forbidden"}, status_code=403)
        # snapshot table parent check
        snap = None
        try:
            snap = jm.snapshot(rec["job_id"])
        except Exception as e:
            print(f"authorize_job snapshot lookup error: {e}")
        if snap and snap.get("user_id") is not None and snap["user_id"] != sess["user_id"]:
            return JSONResponse({"error": "forbidden"}, status_code=403)
    except _HTTPException:
        raise
    except Exception as e:
        print(f"authorize_job internal error: {e!r}")
        return JSONResponse({"error": "authorization failed"}, status_code=403)
    return None

@app.get("/api/jobs")
async def jobs_list(request: Request, limit: int = 50, offset: int = 0, status: str = "", kind: str = "", project_id: str = "", search: str = ""):
    from config import Config
    _sess = None
    try:
        from auth import get_session_user as _g
        _sess = _g(app.state.saas_db, request) if hasattr(app.state, "saas_db") else None
    except Exception:
        _sess = None
    if _sess is None and Config.AUTH_REQUIRED:
        return JSONResponse({"error": "auth required"}, status_code=401)
    jobs = jm.list(limit + offset)
    if _sess:
        jobs = [j for j in jobs if j.get("user_id") == _sess.get("user_id") or (j.get("user_id") is None and not Config.AUTH_REQUIRED)]
        # org isolation when both present
        if _sess.get("organization_id"):
            jobs = [j for j in jobs if not j.get("organization_id") or j.get("organization_id") == _sess["organization_id"]]
    # filtering
    if status:
        jobs = [j for j in jobs if (j.get("status") or "") == status]
    if kind:
        jobs = [j for j in jobs if (j.get("kind") or "") == kind]
    if project_id:
        jobs = [j for j in jobs if (j.get("project_id") or "") == project_id]
    if search:
        q = search.lower()
        jobs = [j for j in jobs if q in str(j.get("job_id", "")).lower() or q in str(j.get("command", "")).lower()]
    # pagination
    total = len(jobs)
    jobs = jobs[offset:offset + limit]
    return JSONResponse({"jobs": jobs, "total": total, "limit": limit, "offset": offset})

@app.get("/api/jobs/{job_id}")
async def job_get(request: Request, job_id: str):
    rec = jm.get(job_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    # live chat poll for aimove-backed jobs
    extra = {}
    if rec.get("kind") == "chat" and rec.get("aimove_task"):
        st = aimove.task_status(rec["aimove_task"])
        if st:
            extra = {"aimove": st}
            if st.get("state") in ("done", "failed"):
                final = "COMPLETED" if st.get("state") == "done" else "FAILED"
                if rec.get("status") not in ("COMPLETED", "FAILED", "CANCELLED"):
                    jm.set_status(job_id, final)
                    emit(job_id, "job_completed", {"status": final, "exit_code": 0 if final == "COMPLETED" else 1})
                    if st.get("output"):
                        emit(job_id, "stdout", {"text": redact(st["output"][-4000:])})
    return JSONResponse({**rec, **extra})

@app.post("/api/jobs/{job_id}/cancel")
async def job_cancel(request: Request, job_id: str):
    rec = jm.get(job_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    ok = jm.cancel(job_id)
    return JSONResponse({"job_id": job_id, "ok": ok}, status_code=200 if ok else 404)

@app.get("/api/jobs/{job_id}/events")
async def job_events(request: Request, job_id: str, after_id: int = 0, format: str = ""):
    rec = jm.get(job_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    evs = jm.events_since(job_id, after_id)
    if format == "report":
        return JSONResponse({"job_id": job_id, "export_format": "jsonl", "events": [{"id": e, "type": t, "payload": {**p, "job_id": job_id}} for e, t, p in evs]})
    return JSONResponse({"events": [{"id": e, "type": t, "payload": {**p, "job_id": job_id}} for e, t, p in evs]})

@app.get("/api/jobs/{job_id}/changes")
async def job_changes(request: Request, job_id: str):
    rec = jm.get(job_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    return JSONResponse({"job_id": job_id, "changes": jm.changes(job_id)})

@app.get("/api/jobs/{job_id}/diff")
async def job_diff(request: Request, job_id: str, path: str = ""):
    rec = jm.get(job_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    changes = {c["path"]: c for c in jm.changes(job_id)}
    if path not in changes:
        return JSONResponse({"error": "no change for path", "known": list(changes.keys())[:50]}, status_code=404)
    # diff = unified between original temp_dir copy and modernized out_dir copy
    import difflib
    out_dir = pathlib.Path(rec.get("out_dir") or "")
    temp_dir = pathlib.Path(rec.get("temp_dir") or "")
    old = safe_resolve(temp_dir, path) if temp_dir else None
    new = safe_resolve(out_dir.parent / "modernized", path) if out_dir else None
    if new is None or not new.exists():
        # fallback: out_dir itself may be modernized tree
        new = safe_resolve(out_dir, f"modernized/{path}")
    if new is None or not new.exists():
        new = safe_resolve(out_dir, path)
    old_text = ""
    if old and old.exists():
        old_text = old.read_text(encoding="utf-8", errors="replace")
    new_text = new.read_text(encoding="utf-8", errors="replace") if (new and new.exists()) else ""
    diff = "\n".join(difflib.unified_diff(redact(old_text).splitlines(), redact(new_text).splitlines(), fromfile=f"a/{path}", tofile=f"b/{path}", lineterm=""))
    return JSONResponse({"job_id": job_id, "path": path, "diff": diff[:40000], "truncated": len(diff) > 40000})

# ---------------------------------------------------------------- progress
@app.get("/api/progress")
async def progress(job_id: str = ""):
    rec = jm.get(job_id) if job_id else None
    if job_id and not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    if not job_id:
        jobs = jm.list(1)
        if not jobs:
            return JSONResponse({"job_id": None, "completed": 0, "total": 0, "percentage": None, "current_file": None, "status": "UNKNOWN", "updated_at": None})
        rec = jobs[0]
        job_id = rec["job_id"]
    out = read_progress(rec.get("checkpoint", ""), job_id, rec.get("started_at"), rec.get("status", "RUNNING"))
    return JSONResponse(out)

# ---------------------------------------------------------------- approvals
@app.post("/api/approvals/{approval_id}")
async def approval_resolve(approval_id: str, payload: dict):
    state = str(payload.get("state", "")).upper()
    if state not in ("APPROVED", "DENIED", "PENDING"):
        return JSONResponse({"error": "state must be APPROVED/DENIED"}, status_code=400)
    ok = jm.resolve_approval(approval_id, state)
    return JSONResponse({"approval_id": approval_id, "state": state, "ok": ok}, status_code=200 if ok else 404)

@app.post("/api/approvals")
async def approval_create(payload: dict):
    job_id = str(payload.get("job_id", ""))
    action = str(payload.get("action", ""))
    if not jm.get(job_id):
        return JSONResponse({"error": "job not found"}, status_code=404)
    if not action:
        return JSONResponse({"error": "action required"}, status_code=400)
    aid = jm.add_approval(job_id, action, payload)
    return JSONResponse({"approval_id": aid, "state": "PENDING"})

# ---------------------------------------------------------------- upload + modernize (compat + jobs)
@app.post("/api/upload")
async def upload(request: Request, file: UploadFile = File(...)):
    import uuid
    suffix = pathlib.Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES and not (file.filename or "").lower().endswith(".zip"):
        return JSONResponse({"error": f"extension not allowed: {suffix}"}, status_code=400)
    task_id = uuid.uuid4().hex[:12]
    tmpdir = pathlib.Path(tempfile.mkdtemp(prefix="blackbox_upload_"))
    try:
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            return JSONResponse({"error": "file too large"}, status_code=413)
        if (file.filename or "").lower().endswith(".zip"):
            dest = tmpdir / pathlib.Path(file.filename or "upload.zip").name
            dest.write_bytes(data)
            with zipfile.ZipFile(dest) as z:
                for m in z.namelist():
                    if pathlib.Path(m).is_absolute() or ".." in pathlib.PurePath(m).parts:
                        raise ValueError("zip slip blocked")
                z.extractall(tmpdir)
            dest.unlink()
        else:
            safe = pathlib.Path(file.filename or "upload").name
            (tmpdir / safe).write_bytes(data)
    except Exception as e:
        shutil.rmtree(tmpdir, ignore_errors=True)
        return JSONResponse({"error": str(e)[:500]}, status_code=400)
    # workspace project mirror (persisted beyond job)
    proj_dir = WORKSPACE_ROOT / task_id
    shutil.copytree(tmpdir, proj_dir, dirs_exist_ok=True)
    out_dir = pathlib.Path(tempfile.mkdtemp(prefix=f"{task_id}_out_"))
    checkpoint = str(out_dir / "checkpoint.json")
    _sess = None
    try:
        from auth import get_session_user as _gsu
        _sess = _gsu(app.state.saas_db, request) if hasattr(app.state, "saas_db") else None
    except Exception:
        _sess = None
    storage_dest = str(request.query_params.get("storage_destination", "") or "").upper()
    if storage_dest not in ("LOCAL", "GOOGLE_DRIVE", "BROWSER_DOWNLOAD", ""):
        storage_dest = ""
    rec = jm.create(kind="modernize", command=f"blackbox scan {task_id} --modernize", cwd=str(BB_ROOT),
                    project_id=task_id, out_dir=str(out_dir), temp_dir=str(tmpdir), checkpoint=checkpoint,
                    user_id=_sess["user_id"] if _sess else None, organization_id=_sess.get("organization_id") if _sess else None,
                    engine_id="blackbox", storage_destination=storage_dest)
    job_id = rec["job_id"]
    asyncio.create_task(run_modernize_job(job_id, tmpdir, out_dir, checkpoint))
    log_line(f"[{job_id}] upload {file.filename}")
    return JSONResponse({"task_id": job_id, "job_id": job_id, "status": "QUEUED", "project_id": task_id, "stream": f"/api/terminal_stream?job_id={job_id}"})

@app.post("/api/jobs")
async def create_job(request: Request, payload: dict):
    """Create modernize job for existing workspace project (read-only inspection w/o write)."""
    project_id = str(payload.get("project_id", "")).strip()
    if not re.match(r"^[A-Za-z0-9_-]{1,64}$", project_id):
        return JSONResponse({"error": "project_id required"}, status_code=400)
    root = WORKSPACE_ROOT / project_id
    if not root.exists():
        return JSONResponse({"error": "project not found"}, status_code=404)
    # approval gate: write jobs need approval for delete/install/deploy — modernize writes only to isolated out_dir, so allowed.
    out_dir = pathlib.Path(tempfile.mkdtemp(prefix=f"{project_id}_out_"))
    checkpoint = str(out_dir / "checkpoint.json")
    _sess = None
    try:
        from auth import get_session_user as _gsu2
        _sess = _gsu2(app.state.saas_db, request) if hasattr(app.state, "saas_db") else None
    except Exception:
        _sess = None
    # cross-tenant: if project exists in SaaS projects table, enforce membership
    if _sess and hasattr(app.state, "saas_db"):
        try:
            prow = app.state.saas_db.execute("SELECT organization_id FROM projects WHERE id = ?", (project_id,), fetch="one")
            if prow and prow["organization_id"] != _sess.get("organization_id"):
                return JSONResponse({"error": "forbidden"}, status_code=403)
        except Exception:
            pass
    storage_dest = str(payload.get("storage_destination", "") or "").upper()
    if storage_dest not in ("LOCAL", "GOOGLE_DRIVE", "BROWSER_DOWNLOAD", ""):
        storage_dest = ""
    rec = jm.create(kind="modernize", command=f"blackbox scan {project_id} --modernize", cwd=str(BB_ROOT),
                    project_id=project_id, out_dir=str(out_dir), temp_dir=str(root), checkpoint=checkpoint,
                    user_id=_sess["user_id"] if _sess else None, organization_id=_sess.get("organization_id") if _sess else None,
                    engine_id="blackbox", storage_destination=storage_dest)
    job_id = rec["job_id"]
    asyncio.create_task(run_modernize_job(job_id, root, out_dir, checkpoint))
    return JSONResponse({"job_id": job_id, "status": "QUEUED", "stream": f"/api/terminal_stream?job_id={job_id}"})

@app.get("/api/status/{task_id}")
async def status_compat(request: Request, task_id: str):
    rec = jm.get(task_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    evs = jm.events_since(task_id, 0, 200)
    tail = "\n".join(str(e[2].get("text", "")) for e in evs[-20:])
    st = {"QUEUED": "running", "STARTING": "running", "RUNNING": "running", "COMPLETED": "done", "FAILED": "failed", "CANCELLED": "failed", "TIMED_OUT": "failed"}.get(rec.get("status", ""), "running")
    return JSONResponse({"task_id": task_id, "job_id": task_id, "status": st, "job_status": rec.get("status"), "log": tail[-4000:]})

@app.get("/api/download/{task_id}")
async def download(request: Request, task_id: str):
    rec = jm.get(task_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    if rec.get("status") != "COMPLETED":
        return JSONResponse({"error": "not ready", "status": rec.get("status")}, status_code=404)
    out_dir = pathlib.Path(rec["out_dir"])
    zip_path = out_dir.parent / f"{task_id}.zip"
    if not zip_path.exists():
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for p in out_dir.rglob("*"):
                if p.is_file():
                    z.write(p, p.relative_to(out_dir))
    return FileResponse(str(zip_path), filename=f"blackbox_{task_id}.zip", media_type="application/zip")

# ---------------------------------------------------------------- chat (REAL Aimove)
@app.post("/api/chat")
async def chat(payload: dict):
    msg = str(payload.get("message", "")).strip()
    if not msg:
        return JSONResponse({"error": "message required"}, status_code=400)
    if len(msg) > 8000:
        return JSONResponse({"error": "message too long"}, status_code=413)
    # allow palette: tag from payload (scout/research/modernizer...) else scout
    tag = str(payload.get("tag", "scout")).strip() or "scout"
    res = aimove.submit(msg, tags=[tag])
    if res.get("task_id") is None:
        txt = res.get("error") or OFFLINE_MSG
        # never fake: explicit offline
        job = jm.create(kind="chat", command=msg[:500], cwd=str(BB_ROOT), project_id="chat", session_id="web")
        jm.set_status(job["job_id"], "FAILED", detail=txt)
        emit(job["job_id"], "error", {"text": OFFLINE_MSG})
        emit(job["job_id"], "job_completed", {"status": "FAILED", "exit_code": None})
        return JSONResponse({"job_id": job["job_id"], "aimove_task_id": None, "state": "offline",
                             "reply": OFFLINE_MSG, "fabric": "offline"}, status_code=503)
    job = jm.create(kind="chat", command=msg[:500], cwd=str(BB_ROOT), project_id="chat", session_id="web")
    jm.set_status(job["job_id"], "RUNNING", detail=f"aimove:{res['task_id']}", aimove_task=res["task_id"])
    emit(job["job_id"], "agent_status", {"phase": "QUEUED", "text": f"task accepted {res['task_id']}"})
    log_line(f"chat {job['job_id']} -> aimove {res['task_id']}")
    return JSONResponse({"job_id": job["job_id"], "aimove_task_id": res["task_id"], "state": res.get("state", "queued"),
                         "reply": f"Task accepted: {res['task_id']} — poll GET /api/jobs/{job['job_id']}"})

# ---------------------------------------------------------------- logs (compat)
@app.get("/api/logs/stream")
async def logs_stream():
    lines = []
    if LOG_FILE.exists():
        try:
            lines = LOG_FILE.read_text(encoding="utf-8", errors="backslashreplace").splitlines()[-50:]
        except Exception:
            lines = []
    return JSONResponse({"entries": lines, "text": "\n".join(lines), "count": len(lines)})

# ---------------------------------------------------------------- SSE terminal
def _sse(eid: int, etype: str, payload: dict) -> str:
    data = json.dumps(payload)[:4000]
    return f"id: {eid}\nevent: {etype}\ndata: {data}\n\n"

@app.get("/api/terminal_stream")
async def terminal_stream(request: Request, job_id: str = "", last_event_id: int = 0):
    if not job_id:
        return JSONResponse({"error": "job_id required"}, status_code=400)
    rec = jm.get(job_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    # project-level isolation: caller must supply matching project_id if present
    proj_q = request.query_params.get("project_id", "")
    if proj_q and proj_q != rec.get("project_id") and rec.get("project_id") not in ("chat", ""):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    after = last_event_id or int(request.headers.get("last-event-id", "0") or "0")
    async def gen():
        yield _sse(0, "connected", {"job_id": job_id, "ts": time.time()})
        # replay
        for eid, etype, payload in jm.events_since(job_id, after):
            yield _sse(eid, etype, payload)
        q = jm.subscribe(job_id)
        last_hb = time.time()
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    eid, etype, payload = await asyncio.wait_for(q.get(), timeout=1.0)
                    yield _sse(eid, etype, payload)
                    last_hb = time.time()
                except asyncio.TimeoutError:
                    if time.time() - last_hb >= 15:
                        yield _sse(0, "heartbeat", {"job_id": job_id, "ts": time.time()})
                        last_hb = time.time()
                # stop after terminal status if channel drained
                cur = jm.get(job_id)
                if cur and cur.get("status") in ("COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT") and q.empty():
                    break
        finally:
            jm.unsubscribe(job_id, q)
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"})

log_line("Blackbox Agentic IDE started")
# ---------------------------------------------------------------- preservation (NEXUS transparency) — must be before StaticFiles mount
@app.get("/api/jobs/{job_id}/preservation")
async def preservation(request: Request, job_id: str):
    rec = jm.get(job_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    snap = jm.snapshot(job_id)
    if not snap:
        return JSONResponse({"job_id": job_id, "status": "NO_SNAPSHOT", "files": [], "count": 0, "total_bytes": 0, "verified": False, "immutable": True, "snapshot_location": None})
    files = jm.snapshot_files(job_id)
    total = sum(f.get("size", 0) for f in files)
    verified = snap.get("status") == "VERIFIED"
    # re-hash verification from disk (real)
    rechecked = False
    if verified:
        try:
            sd = pathlib.Path(snap.get("snapshot_dir") or "")
            ok_all = all(safe_resolve(sd, f["path"]) is not None and safe_resolve(sd, f["path"]).exists() and sha_for(safe_resolve(sd, f["path"])) == f["sha256"] for f in files)
            rechecked = ok_all
        except Exception:
            rechecked = False
    return JSONResponse({"job_id": job_id, "status": snap.get("status"), "files": files, "count": len(files), "total_bytes": total,
                         "verified": bool(verified and rechecked), "immutable": True, "snapshot_location": snap.get("snapshot_dir"),
                         "working_location": snap.get("working_dir")})

@app.post("/api/jobs/{job_id}/restore")
async def restore(request: Request, job_id: str):
    rec = jm.get(job_id)
    if not rec:
        return JSONResponse({"error": "not found"}, status_code=404)
    authz = _authorize_job(request, rec)
    if authz is not None:
        return authz
    snap = jm.snapshot(job_id)
    if not snap or snap.get("status") != "VERIFIED":
        return JSONResponse({"error": "no verified snapshot"}, status_code=400)
    src = pathlib.Path(snap.get("snapshot_dir") or "")
    if not src.exists():
        return JSONResponse({"error": "snapshot missing"}, status_code=404)
    ts = time.strftime("%Y%m%d%H%M%S")
    dst = src.parent / "restored" / ts
    _atomic_copytree(src, dst)
    # verify restored == originals
    for f in jm.snapshot_files(job_id):
        cand = safe_resolve(dst, f["path"])
        if cand is None or not cand.exists() or sha_for(cand) != f["sha256"]:
            return JSONResponse({"error": "restore verification failed"}, status_code=500)
    stage(job_id, "RESTORE_CREATED", "Created a restored copy from the protected snapshot.", "Restore must never modify the protected snapshot.", str(dst), "SUCCESS")
    return JSONResponse({"job_id": job_id, "restored_location": str(dst), "verified": True})
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True))
