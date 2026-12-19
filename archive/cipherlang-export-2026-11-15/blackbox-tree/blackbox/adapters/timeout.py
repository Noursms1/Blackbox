"""Subprocess-isolated parsing for true wall-clock timeouts (Phase 4.5).

`collect_facts` runs in-process by default (fast, no overhead). When the CLI is
invoked with `--timeout SEC>0`, every file is parsed in a *separate* worker
process (`python -m blackbox.adapters._worker`) so a hung parser can be killed
after SEC seconds without stopping the scan.

Honesty rule: if the worker cannot be spawned (no subprocess support), we
record `parser_status=UNPARSED` with kind `subprocess_unavailable` and fall
back to in-process behaviour is NOT silent — the report says which mode ran.
"""
from __future__ import annotations

import json
import subprocess
import sys

WORKER_CMD = [sys.executable, "-m", "blackbox.adapters._worker"]


def collect_facts_timeouted(rel_path, lid, text, timeout_sec=10.0,
                            strict=False, allow_fallback=True, max_chars=2_000_000):
    """Run collect_facts() in a worker; kill on timeout. Returns FileFacts."""
    from .registry import collect_facts  # local to avoid cycle at import
    from .base import FileFacts

    payload = json.dumps({"path": rel_path, "lid": lid, "text": text,
                          "strict": strict, "allow_fallback": allow_fallback,
                          "max_chars": max_chars})
    try:
        proc = subprocess.run(WORKER_CMD, input=payload, capture_output=True,
                              text=True, timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        facts = FileFacts(path=rel_path, lang=lid, unparsed=True,
                          parser_status="PARSE_ERROR",
                          parser_errors=[{"grammar": lid, "version": "",
                                          "cause": f"wall-clock timeout after {timeout_sec}s",
                                          "kind": "timeout"}],
                          adapter_id=f"regex-{lid}@v3", strict=strict)
        facts.notes.append(f"Timeout: worker killed after {timeout_sec}s; file retained PARSE_ERROR")
        return facts
    except Exception as e:
        facts = FileFacts(path=rel_path, lang=lid, unparsed=True,
                          parser_status="PARSE_ERROR",
                          parser_errors=[{"grammar": lid, "version": "",
                                          "cause": f"subprocess spawn failed: {e}",
                                          "kind": "subprocess_unavailable"}],
                          adapter_id=f"regex-{lid}@v3", strict=strict)
        return facts
    if proc.returncode != 0:
        facts = FileFacts(path=rel_path, lang=lid, unparsed=True,
                          parser_status="PARSE_ERROR",
                          parser_errors=[{"grammar": lid, "version": "",
                                          "cause": f"worker rc={proc.returncode}: {proc.stderr[-400:]}",
                                          "kind": "worker_error"}],
                          adapter_id=f"regex-{lid}@v3", strict=strict)
        return facts
    try:
        data = json.loads(proc.stdout)
    except Exception as e:
        facts = FileFacts(path=rel_path, lang=lid, unparsed=True,
                          parser_status="PARSE_ERROR",
                          parser_errors=[{"grammar": lid, "version": "",
                                          "cause": f"worker output undecodable: {e}",
                                          "kind": "worker_bad_output"}],
                          adapter_id=f"regex-{lid}@v3", strict=strict)
        return facts
    # Rebuild FileFacts from dict (worker serializes it).
    facts = FileFacts(path=data["path"], lang=data["lang"],
                      unparsed=data["unparsed"], parser_status=data["parser_status"],
                      parser_errors=data["parser_errors"], adapter_id=data["adapter_id"],
                      strict=data.get("strict", False))
    facts.notes = list(data.get("notes", []))
    facts.globals_ = list(data.get("globals_", []))
    facts.external_calls = list(data.get("external_calls", []))
    from .base import Symbol
    for sd in data.get("symbols", []):
        facts.symbols.append(Symbol(**sd))
    facts.imports = list(data.get("imports", []))
    return facts
