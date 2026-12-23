import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DECLARATIONS_PATH = os.path.join(BASE_DIR, "config", "declarations.json")


def load_declarations(path=None):
    target = path or DECLARATIONS_PATH
    try:
        with open(target, "r", encoding="utf-8") as stream:
            document = json.load(stream)
    except (OSError, ValueError):
        return {"tools": {}, "prohibited_actions": []}
    document.setdefault("tools", {})
    document.setdefault("prohibited_actions", [])
    return document


def decide(tool_id, declarations=None):
    return _decide(tool_id, declarations)


def _decide(tool_id, declarations=None):
    declared = (declarations or load_declarations()).get("tools") or {}
    prohibited = (declarations or load_declarations()).get("prohibited_actions") or []
    row = declared.get(tool_id)
    if not isinstance(row, dict):
        return {"decision": "needs_decision", "classes": []}
    if row.get("action") in prohibited:
        return {"decision": "filtered", "classes": sorted(row.get("output_classes") or [])}
    return {"decision": "passes", "classes": row.get("output_classes") or []}


def outer(declarations=None):
    document = declarations or load_declarations()

    def inner():
        return document.get("version")

    return inner


def unrelated(override):
    return override.get("class")
