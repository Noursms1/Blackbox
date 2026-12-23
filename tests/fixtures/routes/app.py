from flask import Flask

import engine.runner as runner

app = Flask(__name__)


def _run_one(tool_id, target, scope_hosts=None):
    return runner.run_tool(tool_id, [target], scope_hosts=scope_hosts)


@app.post("/api/run")
def api_run_tool():
    return _run_one("nmap", "example.test", scope_hosts=["example.test"])


@app.post("/api/recon")
def api_workflow_recon():
    return _run_one("nmap", "example.test")


@app.post("/api/later")
def api_later():
    return _deferred()


def _deferred():
    return runner.run_tool("nmap", ["example.test"])
