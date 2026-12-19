"""Worker entry: `python -m blackbox.adapters._worker` (stdin JSON -> stdout JSON).

Runs ONE collect_facts() in isolation so a caller can timeout/kill it.
Receives {path, lid, text, strict, allow_fallback, max_chars}; emits the
FileFacts fields needed to rebuild it in the parent. Never executes scanned
code — it only parses text with tree-sitter/regex.
"""
import json
import sys
from dataclasses import asdict

from .registry import collect_facts


def main():
    req = json.loads(sys.stdin.read())
    f = collect_facts(req["path"], req["lid"], req["text"],
                      strict=bool(req.get("strict", False)),
                      allow_fallback=bool(req.get("allow_fallback", True)),
                      max_chars=int(req.get("max_chars", 2_000_000)))
    out = {"path": f.path, "lang": f.lang, "unparsed": f.unparsed,
           "parser_status": f.parser_status, "parser_errors": f.parser_errors,
           "notes": f.notes, "globals_": f.globals_, "external_calls": f.external_calls,
           "adapter_id": f.adapter_id, "strict": f.strict,
           "symbols": [asdict(s) for s in f.symbols],
           "imports": f.imports}
    sys.stdout.write(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
