def decide(tool_id):
    return {"decision": "partial", "suppressed": ["missing_header"], "classes": ["tls"]}


def unused():
    return {"decision": "passes", "suppressed": []}
