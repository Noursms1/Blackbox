# Production Readiness — Evidence (2026-11-07)

## PHASE 1 — Environment reconciliation
| Check | Result | Status |
|-------|--------|--------|
| Python (system AND .venv) | 3.12.3 both (`python3 --version`, `.venv/bin/python --version`) | **PASS** |
| tree-sitter rt | 0.26.0 `LANG 15/MIN 13` | **PASS** |
| Grammars (8) | python 0.25.0, javascript 0.25.0, typescript 0.23.2, php 0.25.1, java 0.23.5, c 0.24.2, cpp 0.23.4, c-sharp 0.23.5 | **PASS** |
| Python 3.14 vs 3.12.3 | **No 3.14 reference found anywhere in repo** (`grep -rn "3.14"` empty outside `.venv`). Prior doc confusion resolved: project targets 3.12.x | **PASS** (explained) |
| ARM64/Android ABI | `aarch64`, Android kernel 5.15.180, Python 3.12 ABI (`sys.maxsize` 9223372036854775807). **Termux app NOT present** (no `/data/data/com.termux`, no getprop) | **PARTIAL** (host facts ✓; phone run pending) |
| `pip check` | No broken requirements | **PASS** |

## PHASE 2 — Git integrity
- HEAD `1cd47e0` on `master` (`ref: refs/heads/master` → not detached). Tags: none. **v0.23.5 is a grammar version, not a git tag** (`git tag -l` empty).
- Tracked diff: 4 files (README, cli, languages, report_md) — Previous phases work, not new this round.
- Untracked: 25 paths (adapters/, ir.py, docs/, requirements, research/, scripts/, tests/fixtures, tests — all prior phases). **No deletion, no reset/clean, no commits made** in Phase-2 audit.

## PHASE 3 — Parser reliability
- `ts_available` per language: 8 TS grammars ✓; 7 legacy fallback ✓ (no grammar installed).
- Valid source: 4/4 modern via `cli.scan()` → `TREE_SITTER/TIER_A/OK` (a.py=f, b.js=g, c.c=h, d.cs=X).
- Invalid source (`def broken(((`): retained, `parser_status` recorded, never crash.
- Empty: `empty.py` retained, 0 symbols.
- Unicode (`héllo`, `ü`): retained, extracted (via adapters `TREE_SITTER` where possible; empty-of-symbols heuristic stays `REGEX/OK` — file retained, reported honestly as heuristic, NOT presented as AST-accurate).
- Large (100 funcs): retained, 100 symbols.
- Unsupported (`.zzz`): ignored (no language detected).
- Parser exceptions: `collect_facts` falls back with logged warning + `FALLBACK` + notes; strict blocks with `STRICT_BLOCKED`.
- Provenance: every file/symbol carries `extraction_method` + `provenance_tier`; tiers are **unmeasured labels** (C1 correction retained).

## PHASE 4 — Real project testing (local only, no upload)
Harness: temp dir + local copies (stdlib `encoder.py` 443 lines, `re/__init__.py`, fixtures JS/C/C#) — **no network, no uploads**.
Result: **5 files, 709 LOC, 44 symbols, all `TREE_SITTER/TIER_A/OK`**. (Two lines from samples are unterminated comments.)
- Python: encoder.py 13 symbols, pymod.py parsed (line-counts).

## PHASE 5 — CLI quality
- `blackbox --help`: `--strict/--timeout {scan}` present.
- `blackbox scan --help`: `-o/--out/--strict/--timeout/--json`.
- Exit code on success: **0** (verified via `echo $?`).
- JSON output: valid (keys: tool/version/ir_version/root/strict_mode/generated_utc…).
- Markdown: contains provenance table + fallback section.
- Recursive: scans subdirs with skip dirs + caps (5k).
- `--strict`: demo becomes `STRICT_BLOCKED` (0 symbols, retained, logged).
- `--timeout`: isolated subprocess kill + `PARSE_ERROR/timeout` retained.

## PHASE 6 — Security
- `tests/test_phase4_security.py` (10 tests) PASS: traversal, symlink escape, traversal via temp dirs, malformed, resource caps, timeout cleanup.
- Static-only is proven (no execution of scanned code anywhere in `adapters`).

## PHASE 7 — Release engineering
- `requirements.txt` pinned (`==`) + `requirements-dev.txt` (stdlib-only test note).
- Install guide current: `docs/INSTALLATION.md` + `docs/INSTALLATION_TERMUX.md`.
- Release notes: `CHANGELOG.md` (rc1) + `FINAL_STATE.md`.
- Runbook: `docs/TERMUX_RUNBOOK.md` current.
- Version manifest + SHA256SUMS + tar.gz archive: `research/audits/phase-4.5/` (see RC archive) — **untouched**.
- No native rollback needed (pip wheels verified present for aarch64 in this host).

## PHASE 8 — Final acceptance
See decision below. No new languages, no Graph, no REA integration, no edits to `ir.py`/adapters during audit.
