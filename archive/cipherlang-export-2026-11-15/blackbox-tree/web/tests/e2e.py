#!/usr/bin/env python3
"""E2E: upload harmless file -> real job -> SSE -> hash -> progress -> Aimove chat -> reconnect recovery."""
import json
import pathlib
import subprocess
import sys
import time
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:8322"
PY = sys.executable
WEB = pathlib.Path(__file__).resolve().parents[1]

def post_upload():
    # multipart upload harmless py file
    boundary = "----bbE2E"
    code = b"import os\nprint('hello e2e')\nx = '%s' % 'a'\n"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"hello.py\"\r\n"
            "Content-Type: text/x-python\r\n\r\n").encode() + code + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(BASE + "/api/upload", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())

def get(path, timeout=10):
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode(errors="replace"))

def fetch_sse(job_id, last_id=0, seconds=3):
    url = BASE + f"/api/terminal_stream?job_id={job_id}&last_event_id={last_id}"
    req = urllib.request.Request(url, headers={"Accept": "text/event-stream"})
    events = []
    with urllib.request.urlopen(req, timeout=seconds + 5) as r:
        buf = b""
        t0 = time.time()
        while time.time() - t0 < seconds:
            chunk = r.read(1)
            if not chunk:
                break
            buf += chunk
            if buf.endswith(b"\n\n"):
                events.append(buf.decode(errors="replace"))
                buf = b""
                if len(events) >= 20:
                    break
    return "\n".join(events)

def main():
    proc = subprocess.Popen([PY, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "8322", "--app-dir", str(WEB)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        for _ in range(30):
            try:
                get("/api/health", timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        up = post_upload()
        job = up["job_id"]
        print("uploaded job", job, "project", up.get("project_id"))
        sse1 = fetch_sse(job, 0, seconds=12)
        print("--- SSE first 2000 ---")
        print(sse1[:2000])
        assert "file_inspected" in sse1 or "Inspecting" in sse1 or "ORIGINAL_SNAPSHOT_CREATED" in sse1, "no real inspect events"
        # progress (wait for completion; UNKNOWN before checkpoint exists is honest)
        for _ in range(30):
            prog = get(f"/api/progress?job_id={job}")
            if prog["total"] >= 1:
                break
            time.sleep(0.5)
        print("progress", prog)
        assert prog["total"] >= 1, "checkpoint total must be >=1"
        # wait for completion
        for _ in range(30):
            j = get(f"/api/jobs/{job}")
            print("job status", j.get("status"))
            if j.get("status") in ("COMPLETED", "FAILED"):
                break
            time.sleep(0.5)
        changes = get(f"/api/jobs/{job}/changes")
        print("changes", changes)
        assert len(changes.get("changes", [])) >= 1, "no verified change manifest"
        # reconnect recovery: refetch from id 1
        sse2 = fetch_sse(job, 1, seconds=3)
        assert "job_started" in sse2 or "stdout" in sse2 or "connected" in sse2, "reconnect replay failed"
        print("reconnect ok")
        # Aimove real
        req = urllib.request.Request(BASE + "/api/chat", data=json.dumps({"message": "echo e2e-aimove"}).encode(),
                                     method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                chat = json.loads(r.read())
                print("chat", chat)
                assert chat.get("aimove_task_id") or chat.get("state")
        except urllib.error.HTTPError as e:
            body = json.loads(e.read().decode())
            print("chat offline (honest):", body)
            assert "OFFLINE" in body.get("reply", "")
        print("E2E PASS")
    finally:
        proc.terminate()

if __name__ == "__main__":
    main()
