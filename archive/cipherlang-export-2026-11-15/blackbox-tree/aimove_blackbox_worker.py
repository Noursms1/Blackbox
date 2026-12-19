#!/usr/bin/env python3
"""aimove-blackbox-modernizer — sovereign worker, mandate [modernizer].

Runs Blackbox scan over a legacy project path and reports:
 - detected legacy patterns
 - modernization suggestions (retained from Blackbox report)
 - a shell diff would be produced by a downstream transpiler

The worker itself never mutates legacy code in place (policy: G4).
"""
import hashlib, hmac as hmac_mod, json, os, sys, threading, time, subprocess
from pathlib import Path

NAME = os.environ.get("AIMOVE_AGENT_NAME", "blackbox-modernizer")
MANDATE = [t.strip() for t in os.environ.get("AIMOVE_MANDATE", "").split(",") if t.strip()]
KEY = os.environ.get("AIMOVE_AGENT_KEY", "")

def _resolve_sovereign() -> Path:
    for k in ("SOVEREIGN_ROOT", "SOVEREIGN"):
        v = os.environ.get(k)
        if v:
            return Path(v).expanduser()
    here = Path(__file__).resolve().parent
    for c in [here.parent, here, Path.home()/"sovereign", Path("/sdcard/sovereign-bridge")]:
        if c.is_dir():
            return c
    return here.parent

SOVEREIGN = _resolve_sovereign()
sys.path.insert(0, str(SOVEREIGN/"tools"))
try:
    soval = __import__("soval")
except Exception:
    soval = None

current: dict = {}
lock = threading.Lock()

def out(m: dict):
    sys.stdout.write(json.dumps(m, ensure_ascii=False, separators=(",", ":")) + "\n"); sys.stdout.flush()

def sign(tid: str, ok: bool, output: str, fin: int) -> str:
    payload = json.dumps({"taskId": tid, "ok": ok, "output": output, "finishedAt": fin}, ensure_ascii=False, separators=(",", ":"))
    return hmac_mod.new(KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()

def result(tid: str, ok: bool, output: str):
    fin = int(time.time())
    out({"type": "result", "taskId": tid, "ok": ok, "output": output[-8000:], "sig": sign(tid, ok, output, fin), "finishedAt": fin})

def _audit(kind: str, detail: str):
    if soval is None: return
    try: soval.add(kind, detail)
    except Exception: pass

def _resolve_bb_root() -> Path:
    cands = [
        SOVEREIGN / "Blackbox",
        Path("/root/projects/Blackbox"),
        Path("/sdcard/sovereign-bridge/Blackbox"),
        Path("/storage/emulated/0/sovereign-bridge/Blackbox"),
        Path(__file__).resolve().parent,
    ]
    for c in cands:
        if (c / "blackbox" / "cli.py").exists() or (c / "requirements.txt").exists():
            return c
    return SOVEREIGN / "Blackbox"

def do_scan(path_str: str) -> str:
    p = Path(path_str)
    if not p.exists():
        return f"FAIL: legacy path not found: {p}"
    out_dir = p.parent / (p.name + "_blackbox_out")
    out_dir.mkdir(parents=True, exist_ok=True)
    # run Blackbox scan via module
    bb_root = _resolve_bb_root()
    env = dict(os.environ); env["SOVEREIGN_ROOT"] = str(SOVEREIGN); env["PYTHONPATH"] = str(bb_root) + os.pathsep + env.get("PYTHONPATH", "")
    cmd = [sys.executable, "-m", "blackbox", "scan", str(p), "-o", str(out_dir)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env, cwd=str(bb_root))
        summary = (r.stdout + "\n" + r.stderr).strip()[:4000]
        rp = out_dir / "blackbox-report.json"
        modernized = ""
        if rp.exists():
            data = json.loads(rp.read_text())
            modernized = f"\nModernization report: {out_dir}/blackbox-report.md (files={data.get('files', len(data) if isinstance(data, list) else '?')})"
        _audit("blackbox-modernizer", f"scan {p} -> {out_dir} rc={r.returncode}")
        return f"{'PASS' if r.returncode==0 else 'FAIL rc='+str(r.returncode)}: Blackbox scan of {p}\n{summary}{modernized}"
    except Exception as e:
        _audit("blackbox-modernizer", f"EXCEPTION {e}")
        return f"FAIL EXCEPTION: {e}"

def do_dry_run() -> str:
    # modernizer dry-run: verify worker import + report readiness without side effects
    bb_root = _resolve_bb_root()
    ok = (bb_root / "blackbox" / "cli.py").exists()
    _audit("blackbox-modernizer", f"dry-run bb_root={bb_root} ok={ok}")
    return f"PASS: modernizer dry-run — Blackbox runtime at {bb_root} {'ready' if ok else 'MISSING'} (scope: blackbox scan <path> | modernizer dry-run)"

def handle_assign(msg: dict):
    t = msg["task"]; tid = t["id"]; tags = t.get("tags", []); command = (t["spec"] or {}).get("command", "")
    outside = [x for x in tags if MANDATE and x not in MANDATE]
    if outside:
        _audit("decline", f"{tid} outside mandate {outside}"); out({"type":"decline","taskId":tid,"reason":f"outside mandate: {outside}"}); return
    import re as _re
    cmd_stripped = command.strip()
    if _re.fullmatch(r"\s*modernizer\s+dry-run\s*", cmd_stripped):
        out({"type":"accept","taskId":tid})
        _audit("blackbox-task", f"{tid} modernizer dry-run")
        result(tid, True, do_dry_run())
        return
    m = _re.fullmatch(r"\s*blackbox\s+(scan\s+)?(\S+)\s*", cmd_stripped)
    m2 = _re.fullmatch(r"\s*blackbox\s+dry-run\s*", cmd_stripped)
    if not m and not m2:
        _audit("decline", f"{tid} outside modernizer scope: {command[:60]!r}")
        out({"type":"decline","taskId":tid,"reason":"policy scope: `blackbox scan <path>` | `modernizer dry-run` (offline, pure python)"}); return
    is_dry = bool(m2)
    path = m.group(2) if m else None
    out({"type":"accept","taskId":tid})
    _audit("blackbox-task", f"{tid} start {command[:80]!r}")
    rep = do_dry_run() if is_dry else do_scan(path)
    _audit("blackbox-task", f"{tid} DONE")
    result(tid, True, rep)

def main():
    out({"type":"hello","name":NAME,"capabilities":MANDATE})
    hb = threading.Thread(target=lambda: [(time.sleep(5), out({"type":"heartbeat","task": next(iter(current), None)})) for _ in iter(lambda: True, False)], daemon=True)
    hb.start()
    for line in sys.stdin:
        line=line.strip()
        if not line: continue
        try: msg=json.loads(line)
        except Exception: sys.stderr.write("blackbox: malformed\n"); continue
        if msg.get("type")=="assign": threading.Thread(target=handle_assign, args=(msg,), daemon=True).start()
        elif msg.get("type")=="revoke": _audit("revoke", f"{tid if False else msg.get('taskId','?')} revoked")
        elif msg.get("type")=="shutdown": _audit("shutdown", f"{NAME} shutdown"); return

if __name__=="__main__":
    args=sys.argv[1:]
    if args and args[0] in ("scan",):
        print(do_scan(args[1])); sys.exit(0)
    if args and args[0]!="worker":
        print("usage: aimove_blackbox_worker.py worker|scan <path>"); sys.exit(2)
    main()
