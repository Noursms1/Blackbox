"""blackbox CLI — python -m blackbox scan <path> [-o outdir] [--strict]

P1 (Phase 3): language detection -> adapters.collect_facts -> IR conversion.
Every result records extraction_method + provenance_tier + parser_status +
parser_errors. Strict mode blocks Regex fallback (files retained as
STRICT_BLOCKED, never dropped). Reports never claim heuristic == accurate.
"""
import argparse
import datetime
import json
import logging
import os
import sys
from pathlib import Path

if sys.platform == 'win32':
    os.environ.setdefault('PYTHONUTF8', '1')
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
    except Exception:
        pass
    try:
        sys.stderr.reconfigure(encoding='utf-8', errors='backslashreplace')
    except Exception:
        pass

from . import languages, metrics, graph, score
from .report import write_outputs

log = logging.getLogger("blackbox.cli")

import time as _time

def _agent(phase: str, path: str, msg: str = "", dur_ms: int | None = None, events_file=None):
    label = phase.upper()
    print(f"[AGENT] {label}: {path}" + (f" — {msg}" if msg else ""), flush=True)
    if events_file is not None:
        try:
            ev = {"ts": datetime.datetime.utcnow().isoformat() + "Z", "phase": label, "path": path,
                  "msg": msg[:500], "duration_ms": dur_ms}
            try:
                with open(events_file, "a", encoding="utf-8") as f:
                    f.write(json.dumps(ev) + "\n")
            except Exception:
                pass
        except Exception:
            pass

_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "out", "dist", "build", ".idea", ".vscode"}
_MAX_FILE = 2_000_000
_MAX_PROJECT_FILES = 5_000


def collect(root, max_files=None):
    """Walk root safely: no symlink following, file caps, path confinement.

    max_files caps the returned list (testing --max-files). Default honors
    _MAX_PROJECT_FILES. Returns list of (Path absolute, lang_id).
    """
    root = Path(root).resolve()
    files = []
    for dp, dns, fns in os.walk(root, followlinks=False):
        # do not descend into symlinked dirs or skip dirs
        dns[:] = [d for d in dns
                  if d not in _SKIP_DIRS and not Path(dp, d).is_symlink()]
        for fn in fns:
            cap = max_files or _MAX_PROJECT_FILES
            if len(files) >= cap:
                log.warning("project file cap reached (%d); stopping walk", cap)
                return files
            p = Path(dp) / fn
            try:
                if p.is_symlink():
                    log.warning("skipping symlinked file: %s", p)
                    continue
                # confinement: resolved path must stay under root
                try:
                    rp = p.resolve()
                    rp.relative_to(root)
                except Exception:
                    log.warning("skipping file outside root (traversal): %s", p)
                    continue
                lid = languages.detect_by_extension(p)
                if not lid:
                    try:
                        if p.stat().st_size > _MAX_FILE:
                            continue
                        with open(p, "r", encoding="utf-8", errors="ignore") as f:
                            head = f.read(_MAX_FILE)
                        lid = languages.detect_by_content(head)
                    except Exception:
                        lid = None
                if lid:
                    files.append((rp, lid))
            except Exception as e:  # one bad file must not stop the scan (spec §9)
                log.warning("collect skipping %s: %s", p, e)
                continue
    return files


def _facts_to_legacy(lid, facts, spec):
    """Map IR-ish FileFacts -> legacy dict shape that graph/score expect.

    Preserves old keys and ADDS provenance keys. Never claims heuristic is accurate.
    """
    from .adapters.base import SRC_AST  # noqa
    sym_dicts = []
    for i, s in enumerate(facts.symbols):
        sym_dicts.append({
            "name": s.name, "line": s.line, "end_line": s.end_line,
            "kind": s.kind,
            "source": "ast" if s.source == SRC_AST else "heuristic",
            "extraction_method": ("TREE_SITTER" if s.source == SRC_AST else "REGEX"),
            "provenance_tier": ("TIER_A" if s.source == SRC_AST else "TIER_B"),
            "complexity": s.complexity,
            "calls": list(s.calls or []),
        })
    import_targets = [str(i.get("target", i)) if isinstance(i, dict) else str(i)
                      for i in facts.imports]
    # call_sites: symbol name -> callees (legacy shape for graph.build)
    call_sites = {s.name: list(s.calls or []) for s in facts.symbols if s.calls}
    sym_names = {s.name for s in facts.symbols}
    internal = sorted({c for s in facts.symbols for c in (s.calls or []) if c in sym_names})
    # file-level method/tier (first symbol's tier, or adapter marker). Empty
    # files still report the grammar that ran (not REGEX by default).
    _aid = facts.adapter_id or ""
    if facts.symbols:
        fm = "TREE_SITTER" if facts.symbols[0].source == SRC_AST else "REGEX"
        ft = "TIER_A" if facts.symbols[0].source == SRC_AST else "TIER_B"
    elif facts.parser_status in ("OK",) and _aid.startswith("ts-"):
        fm, ft = "TREE_SITTER", "TIER_A"
    elif facts.parser_status == "STRICT_BLOCKED":
        fm, ft = "REGEX", "TIER_B"  # blocked; method retained for audit clarity
    elif _aid.startswith("ts-"):
        fm, ft = "TREE_SITTER", "TIER_A"
    else:
        fm, ft = "REGEX", "TIER_B"
    return {
        "language": lid,
        "language_name": spec["name"],
        "family": spec["family"],
        "symbols": sym_dicts,
        "n_symbols": len(sym_dicts),
        "imports": import_targets,
        "imports_ir": [{"target": i.get("target", ""), "source": i.get("source", "heuristic"),
                        "confidence_target": i.get("confidence"),
                        "extraction_method": ("TREE_SITTER" if i.get("source") == "ast" else "REGEX"),
                        "provenance_tier": ("TIER_A" if i.get("source") == "ast" else "TIER_B")}
                       for i in facts.imports if isinstance(i, dict)],
        "internal_calls": internal,
        "external_calls": list(facts.external_calls or []),
        "call_sites": call_sites,
        "extraction_method": fm,
        "provenance_tier": ft,
        "parser_status": facts.parser_status,
        "parser_errors": list(facts.parser_errors or []),
        "adapter_id": facts.adapter_id,
        "notes": list(facts.notes or []),
        "globals": list(facts.globals_ or []),
    }


def scan(root, outdir, strict=False, allow_fallback=True, max_chars=2_000_000,
         timeout_sec=0.0, modernize=False, llm_fallback=False, allow_global_rewrite=False, max_files=None):
    """Scan root -> reports. Signature compatible with legacy scan(root, outdir).

    timeout_sec>0 enables subprocess isolation per file (true wall-clock
    timeout; one hung file cannot stop the scan). timeout_sec==0 (default)
    runs in-process (fast). Reports always state which mode ran for failures.
    """
    from .adapters.registry import collect_facts as _collect_facts
    from . import ir as _ir

    use_isolation = bool(timeout_sec and timeout_sec > 0)
    _collect = None
    if use_isolation:
        from .adapters.timeout import collect_facts_timeouted as _collect

    def _run(rel, lid, text):
        if use_isolation:
            return _collect(rel, lid, text, timeout_sec=timeout_sec, strict=strict,
                            allow_fallback=allow_fallback, max_chars=max_chars)
        return _collect_facts(rel, lid, text, strict=strict,
                              allow_fallback=allow_fallback, max_chars=max_chars)

    root = Path(root).resolve()
    files = collect(root, max_files=max_files)
    result_files = {}
    ir_symbols, ir_deps = [], []
    outdir_p = Path(outdir or "out")
    _events = outdir_p / "agent_events.jsonl"
    try:
        outdir_p.mkdir(parents=True, exist_ok=True)
        _events.write_text("", encoding="utf-8")
    except Exception:
        pass
    # batched processing with checkpoint after each batch (timeout fix)
    for _i, (p, lid) in enumerate(files):
        rel = str(p.relative_to(root)).replace("\\", "/")
        _t0 = _time.time()
        _agent("Inspecting", rel, lid, None, _events)
        _agent("Analyzing", rel, f"{(_i+1)}/{len(files)}", None, _events)
        try:
            if p.stat().st_size > _MAX_FILE:
                # retain file, do not drop it (C6 / spec §7.10)
                facts = _run(rel, lid, "x" * (max_chars + 1))
                text = ""
            else:
                text = p.read_text(encoding="utf-8", errors="ignore")
                facts = _run(rel, lid, text)
        except Exception as e:
            _dur = int((_time.time() - _t0) * 1000)
            _agent("FAILED", rel, str(e)[:300], _dur, _events)
            _agent("ERROR", rel, str(e)[:300], _dur, _events)
            # one bad file never stops the scan; retain with error
            from .adapters.base import FileFacts
            facts = FileFacts(path=rel, lang=lid, unparsed=True, parser_status="PARSE_ERROR",
                              parser_errors=[{"grammar": lid, "version": "", "cause": str(e), "kind": "io_error"}],
                              adapter_id=f"regex-{lid}@v3", strict=strict)
            text = ""
            log.warning("scan failed for %s: %s", rel, e)
        m = metrics.count_lines(text, lid)
        cplx = metrics.complexity(lid, text)
        # keep per-symbol complexity from adapters when present (TIER_A); else metric
        if facts.symbols and facts.symbols[0].complexity is None:
            pass
        spec = languages.spec(lid)
        legacy = _facts_to_legacy(lid, facts, spec)
        legacy["metrics"] = m
        legacy["complexity"] = cplx
        legacy["suggested_target"] = languages.infer_target_language(lid)
        result_files[rel] = legacy
        # A-minimal evidence (Phase 4.3): hash + byte offsets, additive only.
        import hashlib as _hl
        _file_bytes = text.encode("utf-8", errors="ignore")
        _chash = _hl.sha256(_file_bytes).hexdigest()
        _pd = _ir._split_adapter(facts.adapter_id)
        # IR conversion (C4): every symbol + import becomes an IR fact
        for i, s in enumerate(facts.symbols):
            try:
                irs = _ir.to_ir_symbol(s, rel, i)
                sb = _ir.byte_offset_for_line(text, s.line, 1)
                eb = _ir.byte_offset_for_line(text, s.end_line, 1) + (
                    len(text.splitlines(keepends=True)[s.end_line - 1].encode("utf-8"))
                    if 1 <= s.end_line <= len(text.splitlines(keepends=True)) else 0)
                irs.start_byte, irs.end_byte = sb, eb
                irs.content_hash, irs.source_path, irs.evidence_type = _chash, rel, "symbol"
                irs.parser_name, irs.parser_version = _pd
                irs.source_id = _ir.make_evidence(rel, rel, _chash, s.name, sb, eb, "symbol",
                                                  facts.adapter_id)["source_id"]
                ir_symbols.append(irs)
            except Exception as e:
                log.warning("IR conversion skipped %s:%s: %s", rel, s.name, e)
        for j, imp in enumerate(facts.imports):
            if isinstance(imp, dict):
                tgt = str(imp.get("target", ""))
                src = imp.get("source", "heuristic")
                try:
                    _sb = _buf.find(tgt.encode("utf-8")) if tgt else 0
                    _eb = _sb + len(tgt.encode("utf-8")) if _sb >= 0 else 0
                    if _sb < 0:
                        _sb = _eb = 0
                    ir_deps.append(_ir.Dependency(
                        stable_id=f"{rel}::import::{j}",
                        name=f"{rel} -> {tgt}",
                        kind="import", source_file=rel,
                        extraction_method=_ir.ExtractionMethod.TREE_SITTER if src == "ast" else _ir.ExtractionMethod.REGEX,
                        provenance_tier=_ir.ProvenanceTier.TIER_A if src == "ast" else _ir.ProvenanceTier.TIER_B,
                        confidence=float(imp.get("confidence", 0.6)) if imp.get("confidence") is not None else None,
                        parser_status=_ir.ParserStatus.FALLBACK if facts.parser_status == "FALLBACK" else _ir.ParserStatus.OK,
                        adapter_id=facts.adapter_id,
                        source_id=f"{rel}::{tgt}::{_sb}::{_eb}",
                        content_hash=_chash,
                        source_path=rel,
                        start_byte=_sb,
                        end_byte=_eb,
                        evidence_type="import",
                        parser_name=_pd[0],
                        parser_version=_pd[1],
                    ))
                except Exception:
                    continue

        # Live checkpoint every file — atomic rename, real progress only.
        try:
            outdir_p.mkdir(parents=True, exist_ok=True)
            tmp = outdir_p / "checkpoint.json.tmp"
            tmp.write_text(
                json.dumps({"done": _i + 1, "total": len(files), "current_file": rel}, indent=1),
                encoding="utf-8")
            tmp.replace(outdir_p / "checkpoint.json")
        except Exception:
            pass

    file_edges, sym_edges = graph.build(result_files)
    fan = graph.fan_stats(result_files, file_edges)
    ranked = score.score_files(result_files, fan)

    langs_used = sorted({v["language_name"] for v in result_files.values()})
    legacy_n = sum(1 for v in result_files.values() if v["family"] == "legacy")
    per_lang = {}
    for v in result_files.values():
        per_lang[v["language_name"]] = per_lang.get(v["language_name"], 0) + 1
    per_lang = dict(sorted(per_lang.items(), key=lambda kv: -kv[1]))
    by_method = {}
    by_status = {}
    for v in result_files.values():
        by_method[v["extraction_method"]] = by_method.get(v["extraction_method"], 0) + 1
        by_status[v["parser_status"]] = by_status.get(v["parser_status"], 0) + 1

    result = {
        "tool": "blackbox", "version": "0.1.0",
        "ir_version": _ir.IR_VERSION,
        "root": str(root),
        "strict_mode": strict,
        "generated_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "summary": {
            "n_files": len(result_files),
            "loc_code": sum(v["metrics"]["code"] for v in result_files.values()),
            "n_symbols": sum(v["n_symbols"] for v in result_files.values()),
            "languages": langs_used,
            "legacy_pct": round(100 * legacy_n / max(1, len(result_files))),
            "total_complexity": sum(v["complexity"] for v in result_files.values()),
            "per_language_top": per_lang,
            "by_extraction_method": by_method,
            "by_parser_status": by_status,
            # provenance note (C1): tiers are UNMEASURED labels, not accuracy.
            "provenance_note": ("TIER_A=TREE_SITTER-derived, TIER_B=REGEX-derived; both are "
                                "unmeasured provenance labels (no Ground Truth / Precision / Recall)."),
        },
        "files": result_files,
        "file_edges": {k: sorted(v) for k, v in file_edges.items()},
        "sym_edges": [{"from": list(k), "to": sorted(v)} for k, v in sym_edges.items()],
        "fan": fan,
        "ranked": ranked,
    }

    outdir = Path(outdir or "out")
    outdir.mkdir(parents=True, exist_ok=True)
    write_outputs(result, outdir / "blackbox-report.json", outdir / "blackbox-report.md")
    (outdir / "depends.dot").write_text(graph.to_dot(result_files.keys(), file_edges), encoding="utf-8")

    if modernize:
        from .transpiler import can_modernize, modernize as _modernize
        import py_compile as _pc
        import hashlib as _hl2
        mdir = outdir / "modernized"
        index = {"modernized_files": [], "rules_seen": sorted(
            {r for f in result_files.values() for r in ()}), "skipped": 0, "warnings": [], "llm_fallback": llm_fallback, "regex_results": [], "llm_results": []}
        seen_rules: set[str] = set()
        regex_ok = 0
        regex_fail = 0
        llm_ok = 0
        llm_fail = 0
        for p, lid in files:
            rel = str(p.relative_to(root)).replace("\\", "/")
            _mt0 = _time.time()
            _agent("Modernizing", rel, lid, None, _events)
            if not can_modernize(lid):
                _agent("SKIPPED", rel, f"modernization NOT SUPPORTED for {lid}", int((_time.time() - _mt0) * 1000), _events)
                index["warnings"].append({"path": rel, "warning": f"modernization NOT SUPPORTED for {lid}"})
                index["skipped"] += 1
                index["regex_results"].append({"path": rel, "language": lid, "status": "SKIPPED_NOT_SUPPORTED", "category": "NOT_SUPPORTED"})
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
                res = _modernize(text, lid)
            except Exception as e:
                _agent("FAILED", rel, str(e)[:300], int((_time.time() - _mt0) * 1000), _events)
                _agent("ERROR", rel, str(e)[:300], int((_time.time() - _mt0) * 1000), _events)
                index["warnings"].append({"path": rel, "warning": str(e)})
                index["skipped"] += 1
                index["regex_results"].append({"path": rel, "language": lid, "status": "FAIL", "category": "EXCEPTION"})
                regex_fail += 1
                continue
            _agent("Validating", rel, f"rules={sorted(res.rules_applied)[:5]}", None, _events)
            seen_rules.update(res.rules_applied)
            target = mdir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(res.output, encoding="utf-8")
            orig_hash = _hl2.sha256(text.encode()).hexdigest()
            new_hash = _hl2.sha256(res.output.encode()).hexdigest()
            # py_compile check determines REGEX success
            compiles = True
            try:
                _pc.compile(str(target), doraise=True)
            except Exception:
                compiles = False
            # percent-format vs f-string collision heuristic: regex leaves % formatting
            is_limit = (not compiles) or ("%" in res.output and lid == "python" and any("percent" in r for r in res.rules_applied))
            cat = "REGEX_LIMITATION" if is_limit else "OK"
            index["modernized_files"].append({
                "path": rel, "language": lid, "out": str(target.relative_to(outdir)),
                "rules_applied": res.rules_applied, "warnings": res.warnings,
                "orig_sha256": orig_hash, "new_sha256": new_hash, "py_compile": compiles, "category": cat,
            })
            _agent("DONE", rel, f"{orig_hash[:12]}->{new_hash[:12]} py_compile={compiles}", int((_time.time() - _mt0) * 1000), _events)
            if compiles and not is_limit:
                regex_ok += 1
                index["regex_results"].append({"path": rel, "language": lid, "status": "SUCCESS", "category": cat})
            else:
                regex_fail += 1
                index["regex_results"].append({"path": rel, "language": lid, "status": "FAIL", "category": "REGEX_LIMITATION"})
                # LLM fallback escalation
                if llm_fallback and lid == "python":
                    try:
                        import urllib.request as _ur
                        import urllib.error as _ue
                        import json as _js
                        import time as _t
                        # submit via Aimove fabric
                        task_body = _js.dumps({"spec": {"kind": "sh", "command": f"llm modernize {str(p)}"}, "tags": ["llm-modernizer"]}).encode()
                        req = _ur.Request("http://127.0.0.1:4747/tasks", data=task_body, headers={"content-type": "application/json"}, method="POST")
                        with _ur.urlopen(req, timeout=10) as resp:
                            task = _js.loads(resp.read())
                        tid = task.get("id")
                        t0 = _t.time()
                        status = "UNKNOWN"
                        for _ in range(60):  # up to 30s
                            with _ur.urlopen("http://127.0.0.1:4747/tasks", timeout=5) as resp2:
                                tasks = _js.loads(resp2.read()).get("tasks", [])
                            cur = next((x for x in tasks if x.get("id") == tid), None)
                            if cur and cur.get("state") in ("done", "failed"):
                                status = cur["state"]
                                break
                            _t.sleep(0.5)
                        elapsed = _t.time() - t0
                        if status == "done":
                            expected_out = Path(str(p) + ".llm_modern.py")
                            if expected_out.exists():
                                try:
                                    _pc.compile(str(expected_out), doraise=True)
                                    # Guardian SHA check: verify no catastrophic loss (length within 0.2x-5x)
                                    orig_len, new_len = len(text), len(expected_out.read_text(errors="ignore"))
                                    if 0.2 <= (new_len / max(1, orig_len)) <= 5.0:
                                        llm_ok += 1
                                        index["llm_results"].append({"path": rel, "status": "SUCCESS", "elapsed_s": round(elapsed, 2), "output": str(expected_out)})
                                    else:
                                        llm_fail += 1
                                        index["llm_results"].append({"path": rel, "status": "FAIL_GUARDIAN_SHA", "elapsed_s": round(elapsed, 2)})
                                except Exception as e:
                                    llm_fail += 1
                                    index["llm_results"].append({"path": rel, "status": "FAIL_PY_COMPILE", "elapsed_s": round(elapsed, 2), "error": str(e)[:200]})
                            else:
                                llm_fail += 1
                                index["llm_results"].append({"path": rel, "status": "FAIL_NO_OUTPUT", "elapsed_s": round(elapsed, 2)})
                        else:
                            llm_fail += 1
                            index["llm_results"].append({"path": rel, "status": f"FAIL_{status}", "elapsed_s": round(elapsed, 2)})
                    except Exception as e:
                        llm_fail += 1
                        index["llm_results"].append({"path": rel, "status": "FAIL_SUBMIT", "error": str(e)[:200]})
        index["rules_seen"] = sorted(seen_rules)
        # Regex success rate
        total_attempted = regex_ok + regex_fail
        index["regex_success_rate"] = round(regex_ok / max(1, total_attempted) * 100, 1)
        if llm_fallback:
            index["llm_added_rate"] = round(llm_ok / max(1, total_attempted) * 100, 1)
            index["combined_rate"] = round((regex_ok + llm_ok) / max(1, total_attempted) * 100, 1)
            avg = round(sum(r.get("elapsed_s", 0) for r in index["llm_results"] if "elapsed_s" in r) / max(1, len(index["llm_results"])), 2)
            index["avg_llm_time_s"] = avg
            print(f"[blackbox] regex {regex_ok}/{total_attempted}={index['regex_success_rate']}% llm +{llm_ok} combined {index['combined_rate']}% avg_llm {avg}s")
        (outdir / "modernize-index.json").write_text(
            json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[blackbox] modernized {len(index['modernized_files'])} files -> {mdir}/ (rules: {sorted(seen_rules)})")

    s = result["summary"]
    print(f"[blackbox] {s['n_files']} ملفات | {s['loc_code']} LOC | {s['n_symbols']} وحدة | لغات: {', '.join(langs_used)}")
    print(f"[blackbox] methods: {by_method} | statuses: {by_status}" + (" | STRICT" if strict else ""))
    print(f"[blackbox] أعلى 5 أولويات التحديث (درجة مخاطرة هندسية، ليست قياس دقة):")
    for r in ranked[:5]:
        print(f"   {r['rank']}. {r['path']:40s} score={r['score']:4} -> {', '.join(r['suggested_target'])}")
    print(f"[blackbox] مخرجات: {outdir}/blackbox-report.md | *.json | depends.dot")
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(prog="blackbox")
    ap.add_argument("--strict", action="store_true",
                    help="Block Regex fallback; failed files retained as STRICT_BLOCKED")
    ap.add_argument("--timeout", type=float, default=0.0,
                    help="Per-file wall-clock timeout in seconds (subprocess isolation). 0=off.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_scan = sub.add_parser("scan", help="تحليل codebase وإصدار تقرير")
    p_scan.add_argument("path")
    p_scan.add_argument("-o", "--out", default="out")
    p_scan.add_argument("--strict", action="store_true",
                        help="Block Regex fallback; failed files retained as STRICT_BLOCKED")
    p_scan.add_argument("--timeout", type=float, default=0.0,
                        help="Per-file wall-clock timeout in seconds (subprocess isolation). 0=off.")
    p_scan.add_argument("-m", "--modernize", action="store_true",
                        help="Also write modernized/ sources via transpiler (Python/JS)")
    p_scan.add_argument("--llm-fallback", action="store_true",
                        help="Escalate REGEX_LIMITATION failures to llm-modernizer via Aimove")
    p_scan.add_argument("--allow-global-rewrite", action="store_true",
                        help="Opt-in: enable global-state dataclass rewrite (warns by default)")
    p_scan.add_argument("--max-files", type=int, default=None,
                        help="Cap files processed (testing); checkpoints written per 100")
    p_scan.add_argument("--json", action="store_true", help="طباعة JSON على stdout بدل الملخص")
    args = ap.parse_args(argv)
    strict = bool(getattr(args, "strict", False))
    timeout_sec = float(getattr(args, "timeout", 0.0) or 0.0)
    modernize = bool(getattr(args, "modernize", False))
    llm_fallback = bool(getattr(args, "llm_fallback", False))
    # support both parser orders: blackbox --strict scan ... / blackbox scan ... --strict
    result = scan(args.path, args.out, strict=strict, timeout_sec=timeout_sec, modernize=modernize, llm_fallback=llm_fallback)
    if args.json:
        print(json.dumps(result["summary"], indent=2, ensure_ascii=False))
    return 0
