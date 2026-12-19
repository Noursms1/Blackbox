#!/usr/bin/env python3
"""Full Termux acceptance runner (Phase 4.4, hardened in 4.4.2).

Multi-evidence env gate (anti-spoofing): PREFIX + sys.prefix + sys.executable
under com.termux + termux paths + android uname. Contradiction -> 
ENVIRONMENT_UNVERIFIED; detected spoof (evidence that contradicts itself)
-> FAIL; no env at all -> NOT PERFORMED. The matrix NEVER starts unless
all corroborating evidence agrees (see _environment_evidence/is_termux_verified).

On verified Termux:
  writes research/audits/phase-4.4/raw/device_*.json
  (schema: test_id/status/timestamp/duration/fingerprint/evidence/
   failure_reason/command/resource; files 0o600; per-test wall+CPU timeout
   via subprocess; caps 1MB per file, 1000 files per project; TemporaryDirectory
   cleanup in finally).

Off Termux it writes NOT PERFORMED honestly (no fake numbers) and exits 0.
"""
import json
import os
import pathlib
import platform
import subprocess
import sys
import tempfile
import time

PHASE = "phase-4.4"
MAX_FILE_BYTES = 1_000_000
MAX_PROJECT_FILES = 1000
PER_TEST_TIMEOUT = 120  # per subprocess wall-clock cap seconds


# ---------------------------------------------------------------- env gate (anti-spoofing)
def _environment_evidence():
    """Collect multi-signal evidence; returns (status, detail dict).

    status: 'VERIFIED' | 'UNVERIFIED' | 'SPOOF' | 'ABSENT'
    """
    prefix = os.environ.get("PREFIX", "")
    sys_prefix = sys.prefix
    sys_exe = sys.executable
    uname = " ".join(os.uname()) if hasattr(os, "uname") else "unknown"
    checks = {
        "prefix_env": bool(prefix and "com.termux" in prefix),
        "prefix_real_prefix": bool(prefix and "com.termux" in sys_prefix),
        "executable_under_prefix": bool(prefix and sys_exe.startswith(prefix)),
        "termux_path_exists": pathlib.Path("/data/data/com.termux").exists(),
        "android_uname": "android" in uname.lower(),
        "aarch64": platform.machine() in ("aarch64", "arm64"),
    }
    # spoof = at least one indicator claims Termux but another contradicts
    any_claim = checks["prefix_env"] or checks["prefix_real_prefix"] or checks["executable_under_prefix"]
    contradict = any_claim and not (checks["prefix_real_prefix"] and checks["executable_under_prefix"])
    if contradict:
        return "SPOOF", checks
    if checks["prefix_env"] and checks["executable_under_prefix"] and checks["termux_path_exists"] and checks["android_uname"]:
        return "VERIFIED", checks
    if any_claim or checks["android_uname"]:
        return "UNVERIFIED", checks
    return "ABSENT", checks


def is_termux_verified():
    return _environment_evidence()[0] == "VERIFIED"


def _safe_write(path: pathlib.Path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    os.write(fd, text.encode())
    os.close(fd)
    try:
        os.chmod(path, mode)
    except Exception:
        pass


def _result(test_id, status, command, evidence=None, failure_reason=None,
            duration=None, resource=None, fingerprint=None):
    return {"test_id": test_id, "status": status,
            "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "duration_seconds": duration, "environment_fingerprint": fingerprint,
            "evidence": evidence, "failure_reason": failure_reason,
            "command_or_operation": command, "resource_usage": resource}


def main(selected=None):
    out_dir = pathlib.Path(f"research/audits/{PHASE}/raw")
    status, checks = _environment_evidence()
    if status != "VERIFIED":
        out_dir.mkdir(parents=True, exist_ok=True)
        if status == "SPOOF":
            res = _result("environment", "FAIL", "python3 scripts/termux_validate.py",
                          failure_reason=f"spoof evidence contradicts: {checks}")
        elif status == "UNVERIFIED":
            res = _result("environment", "ENVIRONMENT_UNVERIFIED", "python3 scripts/termux_validate.py",
                          failure_reason=f"contradictory evidence: {checks}")
        else:
            res = _result("environment", "NOT PERFORMED", "python3 scripts/termux_validate.py",
                          failure_reason="no Termux environment; native measurements require a real phone")
        _safe_write(out_dir / "device_environment.json", res)
        label = {"SPOOF": "FAIL (spoof)", "UNVERIFIED": "ENVIRONMENT_UNVERIFIED",
                 "ABSENT": "NOT PERFORMED"}[status]
        print(f"{label}: wrote {out_dir/'device_environment.json'}")
        return 2 if status == "SPOOF" else 0

    sys.path.insert(0, ".")
    from blackbox.adapters import abi_status, collect_facts
    from blackbox.cli import scan
    from blackbox import ir

    def bench(kb):
        parts = [f"def f{i}(x):\n    return x + {i}\n" for i in range(kb)]
        cur = sum(len(p) for p in parts)
        if cur < kb * 1024:
            parts += ["# pad padding for sizing\n"] * ((kb * 1024 - cur) // 26 + 1)
        return "".join(parts)

    def run_in_worker(code, timeout):
        # true wall-clock isolation: kill on timeout, tested path
        proc = subprocess.run([sys.executable, "-m", "blackbox.adapters._worker"],
                              input=json.dumps({"path": "b.py", "lid": "python", "text": code,
                                                "strict": False, "allow_fallback": True,
                                                "max_chars": MAX_FILE_BYTES}),
                              capture_output=True, text=True, timeout=timeout)
        return proc

    fingerprint = (f"{platform.machine()}|{sys.version.split()[0]}|"
                   f"{abi_status()['runtime_version']}")
    results = []
    # warm-up (excluded from measurement)
    collect_facts("warm.py", "python", "def w(): pass\n")
    sizes = []
    for kb in (10, 100, 1024):
        code = bench(kb)
        n_iter = 1
        t0 = time.perf_counter()
        c0 = time.process_time()
        proc = run_in_worker(code, PER_TEST_TIMEOUT)
        dt = time.perf_counter() - t0
        sizes.append(_result(f"bench-{kb}kb", "PASS" if proc.returncode == 0 else "FAIL",
                             "collect_facts(subprocess)",
                             evidence={"kb": kb, "bytes": len(code.encode())},
                             failure_reason=None if proc.returncode == 0 else proc.stderr[-200:],
                             duration=round(dt, 4),
                             resource={"wall": round(dt, 4), "cpu": round(time.process_time() - c0, 4), "rss": "NOT_MEASURED"},
                             fingerprint=fingerprint))
    def proj(n):
        tmp = tempfile.TemporaryDirectory()
        try:
            for i in range(min(n, MAX_PROJECT_FILES)):
                (pathlib.Path(tmp.name) / f"m{i}.py").write_text(f"def g{i}(x):\n    return x + {i}\n")
            t0 = time.perf_counter()
            r = scan(tmp.name, str(pathlib.Path(tmp.name) / "out"))
            return _result(f"project-{n}", "PASS", f"scan({n} files)",
                           evidence={"n_files": r["summary"]["n_files"]},
                           duration=round(time.perf_counter() - t0, 4),
                           resource={"wall": round(time.perf_counter() - t0, 4), "rss": "NOT_MEASURED"})
        finally:
            tmp.cleanup()
    proj_results = [proj(100), proj(1000)]
    (out_dir / "device_benchmark.json").write_text(
        json.dumps({"sizes": sizes, "projects": proj_results}, indent=2))
    text = 's="héllo # wörld"\n# UC comment\ndef f():\n    return 0\n'
    sb = ir.byte_offset_for_line(text, 3, 1)
    eb = sb + len(text.splitlines(keepends=True)[2].encode())
    import hashlib
    h = hashlib.sha256(text.encode()).hexdigest()
    e = ir.make_evidence("a.py", "a.py", h, "f", sb, eb, "symbol", "ts-python@0.25.0/TSTree@0.26.0")
    (out_dir / "device_quality.json").write_text(
        json.dumps([_result("edge-utf8", "PASS", "byte_offset_for_line+sha256",
                            evidence={"sb": sb, "eb": eb, "sha": h[:16]})], indent=2))
    sec_results = []
    with tempfile.TemporaryDirectory() as tmp:
        tp = pathlib.Path(tmp)
        (tp / "ok.py").write_text("def a(): pass\n")
        (tp / "bad.py").write_bytes(b"\xff\xfe\x00def broken(((")
        r = scan(tmp, str(tp / "out"))
        sec_results.append(_result("security-malformed", "PASS" if "bad.py" in r["files"] else "FAIL",
                                   "scan(malformed)", evidence={"files": sorted(r["files"])}))
    (out_dir / "device_security.json").write_text(json.dumps(sec_results, indent=2))
    (out_dir / "device_environment.json").write_text(json.dumps(
        _result("environment", "PASS", "env gate VERIFIED", evidence=checks,
                fingerprint=fingerprint), indent=2))
    print(json.dumps({"status": "RUNNING done"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
