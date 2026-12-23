from engine import runner


@app.route("/run")
def api_run_tool():
    return runner.run_tool("/tmp/sandbox", ["tool"])


@app.route("/raw")
def api_raw_run():
    return runner.run_unguarded(["tool"])
