"""The two demo defects, held down by tests.

1. A small upload must never be shown as "0.0 MB".
2. The status a visitor sees must follow the scan result, not a fixed timer, and
   a result that exists on disk must never be unreachable behind a stale record.
"""

from __future__ import annotations

import io
import json
import os
import threading
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

AUTH = {"Authorization": "Bearer test-token"}


def _client(demo) -> TestClient:
    return TestClient(demo.app)


# ---------------------------------------------------------------- sizes


@pytest.mark.parametrize(
    "size, expected",
    [
        (0, "0 B"),
        (1, "1 B"),
        (411, "411 B"),
        (1023, "1023 B"),
        (1024, "1 KB"),
        (1536, "1.5 KB"),
        (26 * 1024, "26 KB"),
        (829 * 1024, "829 KB"),
        (1024 ** 2, "1 MB"),
        (2.2 * 1024 ** 2, "2.2 MB"),
        (60 * 1024 ** 2, "60 MB"),
        (250 * 1024 ** 2, "250 MB"),
        (3 * 1024 ** 3, "3 GB"),
    ],
)
def test_size_units_are_chosen_from_the_value(demo, size, expected):
    assert demo._human(int(size)) == expected


def test_no_file_with_bytes_is_ever_shown_as_zero(demo):
    for size in list(range(1, 5000)) + [10 ** 4, 10 ** 5, 5 * 10 ** 5]:
        shown = demo._human(size)
        assert shown != "0 B" and not shown.startswith("0.0"), (size, shown)


def test_the_index_publishes_no_upload_record(demo):
    """The upload table published every client's file name and size.

    The owner's ruling of 28 December 2026 removed the listing, so what is held
    here is the absence: a size cell that reads correctly on a page that should
    not name the file at all is still a leak. The formatting itself is held by
    `test_no_file_with_bytes_is_ever_shown_as_zero` above.
    """

    demo._record_attempt("probe.zip", 411, "accepted", "2 files in the zip")
    page = _client(demo).get("/", headers=AUTH).text
    assert "probe.zip" not in page
    assert "411 B" not in page
    assert "Recent uploads" not in page


# ------------------------------------------------------- the job record


def test_the_job_record_is_replaced_in_one_step(demo, tmp_path, monkeypatch):
    token = "a" * 32
    (demo.JOBS_DIR / token).mkdir(parents=True)
    demo._save_job(token, {"token": token, "status": "queued"})
    replaced = []
    real_replace = os.replace

    def spy(src, dst):
        replaced.append((str(src), str(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(demo.os, "replace", spy)
    demo._save_job(token, {"token": token, "status": "ok"})
    assert replaced, "the record must be renamed into place, not written in place"
    assert json.loads((demo.JOBS_DIR / token / "job.json").read_text())["status"] == "ok"


def test_a_reader_never_sees_half_a_job_record(demo):
    token = "b" * 32
    (demo.JOBS_DIR / token).mkdir(parents=True)
    demo._save_job(token, {"token": token, "status": "queued", "pad": "x" * 4000})
    stop = threading.Event()
    bad: list[str] = []

    def reader():
        while not stop.is_set():
            job = demo._load_job(token)
            if job is None:
                bad.append("the record was unreadable while it was being written")

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    try:
        for i in range(300):
            demo._save_job(token, {"token": token, "status": "running", "n": i, "pad": "y" * 4000})
    finally:
        stop.set()
        thread.join(timeout=5)
    assert not bad


# ------------------------------------------------------------- status


def _job(demo, token: str, **fields) -> dict:
    (demo.JOBS_DIR / token).mkdir(parents=True, exist_ok=True)
    job = {"token": token, "name": "probe.zip", "bytes": 411, "files_in_zip": 2,
           "created": "2026-12-20 00:00:00 UTC", "status": "queued"}
    job.update(fields)
    demo._save_job(token, job)
    return job


def test_the_status_endpoint_says_queued_then_done(demo):
    token = "c" * 32
    _job(demo, token, status="queued")
    client = _client(demo)
    first = client.get(f"/job/{token}/status.json", headers=AUTH).json()
    assert first["status"] == "queued" and first["done"] is False
    _job(demo, token, status="ok", summary={"total_files": 2, "risks": 1}, duration_seconds=0.4)
    second = client.get(f"/job/{token}/status.json", headers=AUTH).json()
    assert second["status"] == "ok" and second["done"] is True
    assert second["risks"] == 1


def test_the_scanning_page_asks_the_server_instead_of_waiting_for_a_timer(demo):
    token = "d" * 32
    _job(demo, token, status="running")
    page = _client(demo).get(f"/job/{token}/", headers=AUTH).text
    assert f'var token = "{token}"' in page
    assert "/status.json" in page
    assert "location.replace" in page
    # The fallback reload stays, but it is no longer what moves the page.
    assert '<meta http-equiv="refresh" content="30">' in page


def test_a_finished_report_is_served_even_while_the_record_still_says_running(demo):
    token = "e" * 32
    _job(demo, token, status="running")
    out = demo.JOBS_DIR / token / "out"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text("<html>done</html>", encoding="utf-8")
    response = _client(demo).get(f"/job/{token}/files/report.html", headers=AUTH)
    assert response.status_code == 200
    assert "done" in response.text


def test_a_missing_file_is_still_not_found(demo):
    token = "f" * 32
    _job(demo, token, status="ok", files=["report.html"])
    assert _client(demo).get(f"/job/{token}/files/nope.html", headers=AUTH).status_code == 404
    assert _client(demo).get(f"/job/{token}/files/../../etc/passwd", headers=AUTH).status_code == 404


# --------------------------------------------------------- end to end


def _tiny_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "modX.bas",
            'Attribute VB_Name = "modX"\nPublic Sub A()\n    On Error Resume Next\nEnd Sub\n',
        )
        archive.writestr("x.vbp", "Type=Exe\nModule=modX; modX.bas\n")
    return buffer.getvalue()


def test_the_page_shows_the_result_as_soon_as_the_status_says_done(demo):
    client = _client(demo)
    payload = _tiny_zip()
    response = client.post(
        "/scan", headers=AUTH, files={"file": ("tiny.zip", payload, "application/zip")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    token = response.headers["location"].strip("/").split("/")[-1]

    deadline = time.time() + 90
    status = {}
    while time.time() < deadline:
        status = client.get(f"/job/{token}/status.json", headers=AUTH).json()
        if status["done"]:
            break
        time.sleep(0.1)
    assert status.get("done") is True, status
    assert status["status"] == "ok"

    # The invariant the defect broke: the moment the status says done, the
    # result is on the page and the report is fetchable. No window between them.
    page = client.get(f"/job/{token}/", headers=AUTH).text
    assert "Scan in progress" not in page
    assert "<h2>Summary</h2>" in page
    report = client.get(f"/job/{token}/files/report.html", headers=AUTH)
    assert report.status_code == 200
    # And the upload row for this file carries its real size.
    index = client.get("/", headers=AUTH).text
    assert "0.0 MB" not in index


def test_the_job_page_names_the_build_the_job_was_scanned_with(demo):
    client = _client(demo)
    old = "a" * 31 + "b"
    _job(demo, old, status="ok", summary={"total_files": 2}, files=[])
    page = client.get(f"/job/{old}/", headers=AUTH).text
    assert "build not recorded" in page
    fresh = "c" * 31 + "d"
    _job(demo, fresh, status="ok", summary={"total_files": 2}, files=[], engine_build="2247c9d")
    page = client.get(f"/job/{fresh}/", headers=AUTH).text
    assert "build 2247c9d" in page


# ------------------------------------------------------- operating limits


def test_the_limits_are_the_tested_ones(demo):
    assert demo.MAX_FILES == 250
    assert demo.MAX_UNCOMPRESSED == 2560096
    assert demo.MAX_ZIP_BYTES == 5 * 1024 * 1024


def test_the_page_states_the_tested_basis_and_does_not_promise_5000(demo):
    page = _client(demo).get("/", headers=AUTH).text
    assert "up to 250 files" in page
    assert "5000" not in page
    assert "tested" in page


def _zip_of(files: int, size: int = 20) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for i in range(files):
            archive.writestr(f"m{i}.bas", "x" * size)
    return buffer.getvalue()


def test_an_archive_over_the_file_limit_is_refused_before_a_scan(demo):
    client = _client(demo)
    before = len(list(demo.JOBS_DIR.glob("*"))) if demo.JOBS_DIR.is_dir() else 0
    response = client.post(
        "/scan", headers=AUTH,
        files={"file": ("big.zip", _zip_of(251), "application/zip")},
        follow_redirects=False,
    )
    assert response.status_code == 200
    body = response.text
    assert "Not scanned" in body
    assert "251 files" in body and "up to 250" in body
    after = len(list(demo.JOBS_DIR.glob("*"))) if demo.JOBS_DIR.is_dir() else 0
    assert after == before, "a refused archive must not leave a job behind"


def test_an_archive_over_the_byte_limit_is_refused(demo):
    client = _client(demo)
    response = client.post(
        "/scan", headers=AUTH,
        files={"file": ("wide.zip", _zip_of(20, 200_000), "application/zip")},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert "Not scanned" in response.text
    assert "largest this demo has been tested with" in response.text
