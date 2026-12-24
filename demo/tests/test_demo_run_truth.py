"""A run's record must say the run finished, and a dead container must not look alive.

Two instrumentation defects, held down by tests:

1. A successful scan recorded no exit code, so a record that says a report exists
   never said the process that wrote it exited zero. "A file is there" and "the
   run finished" are different facts and the record only carried the first.
2. A scan runs in a thread of the web process. When the container dies the
   thread dies with it and nothing writes the final record, so the job reads
   "running" for as long as the record survives. At startup, every record a
   previous process left open is closed with the reason.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

AUTH = {"Authorization": "Bearer test-token"}


def _job(demo, token: str, **fields) -> dict:
    (demo.JOBS_DIR / token).mkdir(parents=True, exist_ok=True)
    job = {
        "token": token,
        "name": "probe.zip",
        "bytes": 411,
        "files_in_zip": 2,
        "created": "2026-12-20 00:00:00 UTC",
        "status": "queued",
    }
    job.update(fields)
    demo._save_job(token, job)
    return job


def _zip_bytes(files: dict[str, str]) -> bytes:
    buffer = __import__("io").BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


# --------------------------------------------------- the exit code of a finished run


def test_a_successful_scan_records_the_exit_code_it_finished_with(demo, monkeypatch):
    """The success path must carry the same proof the failure path carries."""

    source = (
        "def handler(request):\n"
        "    return request.args['id']\n"
    )
    payload = _zip_bytes({"app.py": source})
    client = TestClient(demo.app)
    response = client.post(
        "/scan",
        headers=AUTH,
        files={"file": ("probe.zip", payload, "application/zip")},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    token = response.headers["location"].split("/")[2]

    deadline = __import__("time").time() + 120
    job = {}
    while __import__("time").time() < deadline:
        job = demo._load_job(token) or {}
        if job.get("status") in ("ok", "failed"):
            break
        __import__("time").sleep(0.5)

    assert job.get("status") == "ok", job
    assert job.get("exit_code") == 0
    assert job.get("finished")
    # The report exists and the record says the process that wrote it exited zero.
    assert (demo.JOBS_DIR / token / "out" / "report.json").is_file()


# ------------------------------------------------- a container that dies mid-scan


def test_startup_closes_a_job_a_dead_container_left_running(demo):
    token = "a1" * 16
    _job(demo, token, status="running")

    closed = demo._reconcile_interrupted_jobs()

    assert closed == 1
    job = demo._load_job(token)
    assert job["status"] == "failed"
    assert job["interrupted"] is True
    assert job["exit_code"] is None
    assert "did not finish" in job["stderr"]
    assert job["finished"]


def test_startup_closes_a_queued_job_the_same_way(demo):
    token = "a2" * 16
    _job(demo, token, status="queued")

    assert demo._reconcile_interrupted_jobs() == 1
    job = demo._load_job(token)
    assert job["status"] == "failed"
    assert "was queued" in job["stderr"]


def test_startup_leaves_a_finished_job_alone(demo):
    ok_token = "b1" * 16
    bad_token = "b2" * 16
    _job(demo, ok_token, status="ok", exit_code=0, duration_seconds=4.2)
    _job(demo, bad_token, status="failed", exit_code=2, stderr="the engine exited 2")

    assert demo._reconcile_interrupted_jobs() == 0
    assert demo._load_job(ok_token)["status"] == "ok"
    assert demo._load_job(ok_token)["exit_code"] == 0
    assert demo._load_job(bad_token)["status"] == "failed"
    assert demo._load_job(bad_token)["exit_code"] == 2


def test_the_reconciliation_is_idempotent(demo):
    token = "c1" * 16
    _job(demo, token, status="running")

    assert demo._reconcile_interrupted_jobs() == 1
    first = demo._load_job(token)
    assert demo._reconcile_interrupted_jobs() == 0
    second = demo._load_job(token)
    assert first == second


def test_the_job_page_says_the_run_was_interrupted_rather_than_showing_progress(demo):
    token = "d1" * 16
    _job(demo, token, status="running")
    demo._reconcile_interrupted_jobs()

    page = TestClient(demo.app).get(f"/job/{token}/", headers=AUTH).text
    assert "did not finish" in page
    # The page no longer polls for a result that will never arrive.
    assert f'var token = "{token}"' not in page
