"""What the demo says it is running, and where that answer comes from.

`build_commit.txt` is a manual convention: it names the last commit that changed
the engine, and a human updates it. It is not the deployed commit. Railway
stamps the commit it built in `RAILWAY_GIT_COMMIT_SHA`, so that value is read
first and the source of the answer is reported beside it. A service that reports
a build without saying which kind of fact it is cannot answer "which code am I
running", which is the question a deployment record exists to answer.
"""

from __future__ import annotations

from demo.tests.conftest import load_app


def _reload(monkeypatch, tmp_path, **env):
    if "RAILWAY_GIT_COMMIT_SHA" not in env:
        monkeypatch.delenv("RAILWAY_GIT_COMMIT_SHA", raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return load_app(monkeypatch, tmp_path)


def test_the_deployed_commit_is_read_from_the_platform_and_named_as_its_source(monkeypatch, tmp_path):
    demo = _reload(monkeypatch, tmp_path, RAILWAY_GIT_COMMIT_SHA="7498452" + "0" * 33)
    assert demo.ENGINE_BUILD == "7498452" + "0" * 33
    assert demo.ENGINE_BUILD_SOURCE == "railway_git_commit_sha"


def test_without_the_platform_stamp_the_file_is_used_and_says_what_it_is(monkeypatch, tmp_path):
    demo = _reload(monkeypatch, tmp_path)
    assert demo.ENGINE_BUILD_SOURCE.startswith("build_commit.txt")
    # The file's value is the last engine commit, not the deployed one, and the
    # source string says so rather than leaving a reader to assume otherwise.
    assert "not the deployed commit" in demo.ENGINE_BUILD_SOURCE


def test_healthz_reports_the_build_and_which_kind_of_fact_it_is(monkeypatch, tmp_path):
    demo = _reload(monkeypatch, tmp_path, RAILWAY_GIT_COMMIT_SHA="abc1234" + "0" * 33)
    from fastapi.testclient import TestClient

    body = TestClient(demo.app).get("/healthz", headers={"Authorization": "Bearer test-token"}).json()
    assert body["build"] == "abc1234" + "0" * 33
    assert body["build_source"] == "railway_git_commit_sha"
    assert body["engine"] == demo.APP_VERSION
