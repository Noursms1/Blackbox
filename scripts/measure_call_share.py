"""Measure the call layer on one tree, split by population class.

The run behind `docs/CALL-RESOLUTION-MEASUREMENT.md`. One language per invocation:

    python scripts/measure_call_share.py <tree> python

The population rule is `klass()`, and the denominator is resolved plus refusals for an
internal reason, with `builtin` and `outside_module` counted apart.
"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from blackbox.callgraph import build_call_graph
from blackbox.reader import read_text_budgeted

PATTERNS = {"python": ("*.py",), "ruby": ("*.rb",), "go": ("*.go",),
            "java": ("*.java",), "php": ("*.php",)}
VENDOR = {"vendor", "vendor_src", "third_party", "thirdparty", "external",
          "node_modules", "bower_components", "Pods"}
TESTS = {"test", "tests", "spec", "specs", "__tests__", "testing"}
GEN_SEG = {"generated", "gen"}
EXTERNAL_REASONS = {"builtin", "outside_module"}

def klass(path):
    parts = path.split("/")
    segs = {p.lower() for p in parts[:-1]}
    base = parts[-1].lower()
    if segs & VENDOR:
        return "vendored"
    if segs & TESTS or base.startswith("test_") or base.endswith(("_test.py","_test.rb","_test.go","_spec.rb")) \
       or base.endswith("test.java") or base.startswith("test"):
        return "tests"
    if segs & GEN_SEG or base.endswith(("_pb2.py", ".pb.go", "_generated.py", ".g.cs", "_generated.java")):
        return "generated"
    return "project"

def read(root, lang):
    texts = {}
    for pat in PATTERNS[lang]:
        for p in sorted(root.rglob(pat)):
            if ".git" in p.parts:
                continue
            texts[p.relative_to(root).as_posix()] = read_text_budgeted(p).text
    return texts

def run(tree, lang):
    root = pathlib.Path(tree)
    texts = read(root, lang)
    if lang == "python":
        g = build_call_graph(texts)
    elif lang == "go":
        from blackbox.callgraph_go import parse_go_mod
        mods = []
        for mp in sorted(root.rglob("go.mod")):
            if any(x in {"vendor","node_modules",".git"} for x in mp.parts):
                continue
            m = parse_go_mod(mp.read_text(encoding="utf-8", errors="replace"),
                             mp.parent.relative_to(root).as_posix() or ".")
            if m is not None:
                mods.append(m)
        g = build_call_graph({}, None, texts, mods)
    elif lang == "ruby":
        g = build_call_graph({}, texts)
    elif lang == "java":
        g = build_call_graph({}, None, None, None, texts)
    elif lang == "php":
        g = build_call_graph({}, None, None, None, None, texts)
    rows = {k: {"resolved":0,"internal":0,"external":0,"reasons":{}} for k in ("project","tests","generated","vendored")}
    for e in g["edges"]:
        rows[klass(e["file"])]["resolved"] += 1
    for it in g["unresolved"]["items"]:
        k = klass(it["file"]); r = it["reason"]
        rows[k]["reasons"][r] = rows[k]["reasons"].get(r,0)+1
        if r in EXTERNAL_REASONS: rows[k]["external"] += 1
        else: rows[k]["internal"] += 1
    out = {"tree": str(root), "language": lang, "files": len(texts),
           "stats": g["stats"], "by_class": rows}
    for k,v in rows.items():
        d = v["resolved"]+v["internal"]
        v["denominator"] = d
        v["share"] = round(100.0*v["resolved"]/d, 2) if d else 0.0
    return out

if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=1))
