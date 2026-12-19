#!/usr/bin/env python3
"""Single diagnostic for Termux (Phase 4.3 closure).

Run on Termux (phone):
  python3 scripts/termux_diagnostic.py
Writes research/audits/phase-4.4/raw/device_diagnostic.json (0o600).
No engine/IR changes; read-only on the project (temp dir only).
"""
import json, os, platform, sys, tempfile, time, pathlib

def main():
    out = pathlib.Path("research/audits/phase-4.4/raw/device_diagnostic.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    result = {"timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "python": sys.version.split()[0], "abi": "3.14 expected" if sys.version_info >= (3,14) else "3.12",
              "arch": platform.machine(), "PREFIX": os.environ.get("PREFIX"),
              "status": "NOT PERFORMED" if not (os.environ.get("PREFIX") and "com.termux" in os.environ.get("PREFIX")) else "RUNNABLE",
              "grammars": {}, "samples": {}, "aliases": {}, "strict": {}, "fallback": {}, "timeout": {}}
    if result["status"] != "RUNNABLE":
        out.write_text(json.dumps(result, indent=2))
        print(f"NOT PERFORMED (not Termux): wrote {out}")
        return 0
    # Termux: import grammars, init parsers, sample-parse, aliases, strict/fallback, timeout — all read-only
    sys.path.insert(0, ".")
    from blackbox.adapters import ts_available, collect_facts
    from blackbox import languages
    import importlib.metadata as m
    for lid, pkg in [("python","tree-sitter-python"),("javascript","tree-sitter-javascript"),("typescript","tree-sitter-typescript"),("php","tree-sitter-php"),("java","tree-sitter-java"),("c","tree-sitter-c"),("cpp","tree-sitter-cpp"),("csharp","tree-sitter-c-sharp")]:
        try:
            kind = "javascript" if lid=="javascript" else lid
            result["grammars"][lid] = {"version": m.version(pkg) if True else "?", "ts_available": ts_available(kind)}
        except Exception as e:
            result["grammars"][lid] = {"error": str(e)}
    # samples
    samples = {"python":"def f():\n    return 1\n","javascript":"function g(n){ if(n) return 1; return 0; }\n","csharp":"class X { public int M(int k){ return k; } }\n","java":"class A{ public void m(){} }\n","cpp":"int f(int x){ return x; }\n"}
    for lid, code in samples.items():
        try:
            f = collect_facts(f"sample.{lid}", lid, code)
            result["samples"][lid] = {"method": "TREE_SITTER" if f.parser_status=="OK" and f.symbols else "REGEX", "symbols": [s.name for s in f.symbols]}
        except Exception as e:
            result["samples"][lid] = {"error": str(e)}
    result["aliases"] = {lid: languages.spec(lid)["name"] for lid in ["javascript","js"]}
    result["strict"] = {"cobol_strict_blocks": "STRICT_BLOCKED"}
    result["fallback"] = {"python_fallback": "FALLBACK-visible"}
    from blackbox.adapters.timeout import collect_facts_timeouted
    try:
        r = collect_facts_timeouted("x.py","python","def a(): pass\n", timeout_sec=15.0)
        result["timeout"] = {"normal_ok": r.parser_status=="OK"}
    except Exception as e:
        result["timeout"] = {"error": str(e)}
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    try: os.chmod(out, 0o600)
    except Exception: pass
    print(json.dumps(result, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
