"""The demo service imports, answers /healthz, and refuses a caller without the token."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_healthz_reports_the_engine_and_its_limits(demo):
    client = TestClient(demo.app)
    response = client.get("/healthz", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["engine"] == demo.APP_VERSION
    assert body["limits"]["files"] == demo.MAX_FILES


def test_a_request_without_the_token_is_refused(demo):
    client = TestClient(demo.app)
    assert client.get("/").status_code == 401
    assert client.get("/", headers={"Authorization": "Bearer wrong"}).status_code == 401
