from __future__ import annotations

import pytest
from blackbox.adapters.java_adapter import _TS_AVAILABLE

pytestmark = pytest.mark.skipif(not _TS_AVAILABLE, reason="tree-sitter-java not available")

from pathlib import Path

from blackbox import storage
from blackbox.scan import scan_project


FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "java"


def test_java_scan_finds_expected_security_issues(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    # copy fixtures
    for name in ["exec.java", "exec_const.java", "sqli.java", "sqli_safe.java", "secret.java", "classes.java"]:
        (src / name).write_text((FIXTURES / name).read_text(encoding="utf-8"), encoding="utf-8")

    db = tmp_path / "bb.db"
    res = scan_project(src, project_name="jproj", db=db)
    assert res["status"] == "completed"
    assert res["total_files"] == 6
    assert res["analysed_files"] == 6

    conn = storage.open_db(db)
    try:
        rows = conn.execute("""
            SELECT f.path AS file_path, ui.reason_code, ui.last_excerpt, ui.severity
            FROM update_items ui
            JOIN files f ON f.id = ui.file_id
            ORDER BY f.path, ui.reason_code
        """).fetchall()
        items = [dict(r) for r in rows]
    finally:
        conn.close()

    def has(path: str, code: str) -> bool:
        return any(i["file_path"] == path and i["reason_code"] == code for i in items)

    assert has("exec.java", "SEC-INJECT")
    assert has("sqli.java", "SEC-INJECT")
    assert has("secret.java", "SEC-SECRET")

    assert not has("exec_const.java", "SEC-INJECT")
    assert not has("sqli_safe.java", "SEC-INJECT")

    # severity for SEC-INJECT/SEC-SECRET is 5
    for i in items:
        if i["reason_code"] in {"SEC-INJECT", "SEC-SECRET"}:
            assert int(i["severity"]) == 5

    # secret redacted
    secret_items = [i for i in items if i["file_path"] == "secret.java" and i["reason_code"] == "SEC-SECRET"]
    assert secret_items
    assert "sk_live_abc123" not in (secret_items[0]["last_excerpt"] or "")
