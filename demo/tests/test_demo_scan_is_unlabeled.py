"""The demo's report is an internal one, and its scan must say so.

A bundle is written for an engagement or not at all: an unnumbered report has to be asked
for with `--unlabeled`, and an engagement would need a register and a key beside the data
it writes into. The demo analyses a zip a visitor uploaded and shows the visitor the
report: there is no client engagement behind it, and its `HOME` is the job's own directory,
so an engagement there would open a register and a key inside the job.

This test observes the argument list the demo actually sends to the engine - not the line
that builds it - so a future edit that drops the flag fails here with the argv in hand.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace


def test_the_demo_scan_asks_for_an_unlabeled_report_and_never_an_engagement(
    demo, monkeypatch
):
    seen: dict[str, object] = {}

    def fake_run(argv, **kwargs):
        seen["argv"] = list(argv)
        seen["kwargs"] = kwargs
        out = Path(argv[argv.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(
            json.dumps({"summary": {"total_files": 1}, "coverage": {}}), encoding="utf-8"
        )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(demo.subprocess, "run", fake_run)

    # The demo keys a job by a 32-character alphanumeric token; anything else is not a
    # job record it will read back.
    token = "0123456789abcdef0123456789abcdef"
    job_dir = demo.JOBS_DIR / token
    job_dir.mkdir(parents=True, exist_ok=True)
    source = job_dir / "source"
    source.mkdir()
    (source / "app.py").write_text("def handler(request):\n    return request.args['id']\n", encoding="utf-8")
    demo._save_job(token, {"token": token, "name": "probe.zip", "status": "queued"})

    demo._run_scan(token, job_dir, source, job_dir / "out")

    argv = seen["argv"]
    assert "--unlabeled" in argv, f"the demo scan does not ask for an unlabeled report: {argv}"
    assert "--engagement" not in argv, f"the demo scan names an engagement it has none of: {argv}"
    # The report is the job's own: the engine writes nothing outside it, which is why an
    # engagement (a register and a key) does not belong on this path.
    assert seen["kwargs"]["env"]["HOME"] == str(job_dir)
    assert demo._load_job(token)["status"] == "ok"
