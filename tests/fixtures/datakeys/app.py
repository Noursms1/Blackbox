from engine import filter


def _for(tool_id):
    return filter.decide(tool_id)


@app.route("/run")
def run():
    return _for("alpha")
