from engine import filter as class_filter


def run(tool_id):
    decision = class_filter.decide(tool_id)
    return decision.get("decision")
