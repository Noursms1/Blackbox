"""One client's report is not another client's business.

The demo had a shared password and an index that listed every job with a link to
its report, so any holder of the password could open any client's report: the
job token was random but the service printed it on a page anyone could load. The
owner's ruling of 28 December 2026: the index does not list jobs, a report is
reachable by its own token only, and the demo states what it does not do.

These tests hold the boundary and the wording. The live service is checked
separately, against the deployment.
"""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

AUTH = {"Authorization": "Bearer test-token"}


def _zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("Main.bas", "Attribute VB_Name = \"Main\"\nSub Go()\nEnd Sub\n")
    return buffer.getvalue()


def _job(demo, token: str, name: str) -> None:
    """A finished job on disk, the shape the index used to publish."""
    job_dir = demo.JOBS_DIR / token
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "out").mkdir(exist_ok=True)
    (job_dir / "out" / "report.html").write_text("<h1>report</h1>", encoding="utf-8")
    (job_dir / "job.json").write_text(
        json.dumps(
            {
                "token": token,
                "name": name,
                "status": "ok",
                "created": "2026-12-28 12:00:00 UTC",
                "product_version": "0.8.6",
                "engine_build": "deadbeef",
                "duration_seconds": 1.0,
                "files_in_zip": 1,
                "summary": {"total_files": 1, "risks": 0},
                "coverage": {},
                "files": [],
            }
        ),
        encoding="utf-8",
    )


def test_the_index_names_no_job_and_links_to_none(demo):
    _job(demo, "a" * 32, "client-one.zip")
    _job(demo, "b" * 32, "client-two.zip")
    # `b` is a real job with its own token; `f` is not a job at all.
    client = TestClient(demo.app)
    body = client.get("/", headers=AUTH).text
    assert "/job/" not in body
    assert "client-one.zip" not in body
    assert "client-two.zip" not in body
    assert "Jobs" not in body
    assert "Recent uploads" not in body


def test_a_report_is_reachable_by_its_own_token_and_not_another(demo):
    _job(demo, "a" * 32, "client-one.zip")
    client = TestClient(demo.app)
    assert client.get(f"/job/{'a' * 32}/", headers=AUTH).status_code == 200
    # A token that names no job opens nothing: the token is the only way in, so
    # an absent one is the whole of "not yours".
    assert client.get(f"/job/{'f' * 32}/", headers=AUTH).status_code == 404
    assert client.get("/job/", headers=AUTH).status_code in (404, 405)
    # The report file itself obeys the same token.
    assert (
        client.get(f"/job/{'a' * 32}/files/report.html", headers=AUTH).status_code
        == 200
    )
    assert (
        client.get(f"/job/{'f' * 32}/files/report.html", headers=AUTH).status_code
        == 404
    )


def test_the_demo_says_what_it_does_not_do(demo):
    client = TestClient(demo.app)
    index = client.get("/", headers=AUTH).text
    for phrase in (
        "What this demo does not do",
        "one tree at a time",
        "cannot tell you what a proposed change would affect",
        "no business impact",
    ):
        assert phrase in index, phrase
    _job(demo, "c" * 32, "client.zip")
    job = client.get(f"/job/{'c' * 32}/", headers=AUTH).text
    assert "What this demo does not do" in job
    assert "one tree at a time" in job


def test_an_upload_lands_on_its_own_job_page(demo):
    client = TestClient(demo.app)
    response = client.post(
        "/scan",
        files={"file": ("client.zip", _zip(), "application/zip")},
        headers=AUTH,
        follow_redirects=False,
    )
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith("/job/")
    token = location.split("/")[2]
    assert len(token) == 32
    # The page it lands on is the client's own, and the index still does not
    # mention it.
    assert client.get(location, headers=AUTH).status_code in (200, 202)
    assert token not in client.get("/", headers=AUTH).text
