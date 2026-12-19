# Controlled Foundation Repair — Unified Report (Tasks 1–4)

**Gates honored:** Task 2 implemented + monitored; Tasks 1/3/4 forensic/report only.
No git commits/reverts, no deletions, no audit rewrites, no dependency installs, no new workers,
no watcher restarts beyond ONE baseline reset (documented). No writes to Blackbox Engine/IR/Parser.
Backups: `/tmp/bridge-backups/pre-task2-*`, `/tmp/bridge-backups/bridge-repo/…`,
`/tmp/bridge-backups/forensic-task1-001/audit.jsonl.orig`.

---

## 1. TASK 1 — Audit chain forensic repair (REPORT)

**Status: PARTIAL (chain FAIL; forensic PASS, rewrite NOT performed per instruction)**

### Writers identified (who can append)
`fahs/aimove_worker.py` (decline/start/done/timeout/shutdown), `agent_kit.py` (revoke/shutdown/exception),
`researcher/aimove_researcher.py` (deny/http/decline/research/sigdb-stage/exception),
`bridge/watcher.py` (divergence/auto-ingest/exceptions), `bridge/bridge.py` (bridge/out/in commits).
Safety freeze: **no mass-pause** was imposed (fabric + watcher remain live); forensic copy was
atomic-read: `/tmp/bridge-backups/forensic-task1-001/audit.jsonl.orig`
`SHA256 84cdf053bf11925cc54ff5d2e1da52b58ede467ae87c4ec5bf5982aa11d74f8a` (5 445 records at copy time).

### Break analysis (line 410)
```
409 409 decline t_direct1 outside mandate ['research'] e49bd49945   (valid vs 408)
410 409 shutdown fahs-worker shutdown by fabric 0765d26c6b          (valid vs 408, NOT vs 409)
411 411 shutdown researcher shutdown by fabric 9dbce5cf3c           (valid vs 410-in-file)
```
- **Cause (proven):** concurrent `load_chain→append` race — both 409 (decline) and 410 (shutdown,
  sent on worker shutdown immediately after the task) loaded the same 409-record prefix (last
  `h = 9cae7b18…` @408) and computed independent `i=409` entries. Record 410 validates against
  408, not against 409-in-file. This is the pre-existing lock-free race in `soval.py:add()`.
- **Records after the break are individually valid** once the broken link is skipped (411 validates
  against 410-in-file; full tolerant scan: exactly ONE break, dup `i=409`, missing `i=410`, no cascade).
- **Restoration evidence available:** the break is purely an indexing/link error; both contested
  entries are separately hashable and consistent with the same predecessor. The archived hashes
  in `.bridge-state` + candidate file hashes provide no independent copy of the missing `i=410`
  payload — it can only be re-derived (not recovered verbatim) from entry fields.

### Repair options (assessment; none executed)
| Option | What it does | Risk |
|---|---|---|
| A. Document-and-continue | Preserve chain; `verify` stays FAIL; note break in every new record | Chain remains permanently broken (`verify` rc=1) |
| B. Renumbered re-chain | Clone with 410→i=410, recompute tail `h`s, archive original+hash, link old/new tips with a migration event | Rewrites tail hashes (auditable but not "original"); allowed only after migration event + human approval |
| C. Re-genesis | Fresh GENESIS chain after break, anchored to old tip | Breaks continuity claim; needs same event + approval |

**Recommended (for approval):** A now (already the status quo), then B after a benchmark
is chosen and the migration event is recorded. **No PASS claimed** on the basis of "error gone".

---

## 2. TASK 2 — De-loop bridge.py (IMPLEMENTED + 5-min gate)

**Status: PASS**

Root cause (verified): `bridge.py` **never created `.backups/` itself** — external backup habits
(this session's cleanup + second actor's snapshots) wrote them **inside the watched tree**, and
`watcher.snap()` + `bridge.sync_in()` treated every backup file as a new host-side event, forcing
flagged syncs. Compounding root cause (found during verification): **sidecar files** (`*.conflict-*`)
inside SPECS trees were exported by `sync_out` (snapshot had no sidecar filter), re-ingested by
`sync_in`, and nested (`…conflict-213625.conflict-231516`) — exponential sidecar growth
(1 139 → 1 471 in 30 s, **382 sidecars in bridge tree**, 4 947 in container trees at start).

Fix applied (only in `bridge.py`/`watcher.py`; unrelated functions untouched):
- `SPECS` excludes `.backups` (plus `guardian/` added to `SPECS`);
  `_is_sidecar()` + `is_excluded()` filter in `snapshot()` (both directions);
  `sync_in` skips `.backups`+sidecars+`__pycache__`; sidecar parent `mkdir` hardening
  (loop-exception `FileNotFoundError` on `guardian/__pycache__` closed);
  `watcher.snap()` excludes `.backups`/sidecars; bridge `.gitignore` + `.backups/`;
  pre-fix copies in `/tmp/bridge-backups/pre-task2-*`.
- `.backups/` relocated to `/tmp/bridge-backups/` (collision-checked; originals kept in
  `bridge-repo/20261107T212810Z/`, `bridge-repo-backups/`, `bridge-loop-backups/`).

Regression test added: `/root/sovereign/tests/test_de_loop.py` (unit: snapshot + snap exclusions)
`→ DE-LOOP REGRESSION: PASS`.

5-minute gate (this round, watcher PID 7743 live, fabric up):
```
sidecars container: 4947 → 4947   (delta 0 over 300 s)
sidecars bridge:    382  → 382    (delta 0 over 300 s)
.backups:           absent at start AND end (no recreation)
watcher:            ALIVE, ticks last 23:54:57 (advancing)
```

**No new sidecars from the loop; earlier `+332`-events were pre-fix epochs.** Historic residues
(4 947 + 382) are preserved for Task 4.

---

## 3. TASK 3 — Git disposition (REPORT ONLY — no commits/reverts)

### Sovereign Bridge (HEAD `4e01cab` — the 8 repaired files are ALREADY captured)
| File | Diff vs HEAD | Source / purpose | Test | Decision |
|---|---|---|---|---|
| `Aimove/README.md` | none (in `4e01cab`) | this mission §3.8 path-doc update | README paths: `$SOVEREIGN_ROOT` | **KEEP** (committed) |
| `Aimove/src/cli.ts` | none | discovery (`AIMOVE_ROOT`, diagnostics) + template/watcher portability | `npm test` 5/5 | **KEEP** (committed) |
| `Aimove/src/fabric.ts` | none in worktree; HEAD vs `4e01cab` = orchestrator's version + our env-expansion | Fabric spawn expansion vs orchestrator `sovereignRootFrom` merge | `npm test` 5/5; live fabric | **KEEP** (committed; bridge copy authoritative) |
| `agent_kit.py` | none | portable root/policy + warnings | unit imports both roots; AST | **KEEP** (committed) |
| `fahs/aimove_worker.py` | none | same; scope/mandate logic untouched | fahs authorized + decline tests | **KEEP** (committed) |
| `fahs/cli.py` | none | portable report root | fahs e2e done | **KEEP** (committed) |
| `researcher/aimove_researcher.py` | none | imports/policy/papers/staging portability | allow-host matrix; research done | **KEEP** (committed) |
| `tools/soval.py` | none | home-runtime resolution + `flock` lock | isolated concurrency 20/20 intact | **KEEP** (committed) |

Only working-tree change at assessment: `M research/audits/sovereign_commercial_readiness.md`
(auditor's post-commit section edit; redundant with the committed copy) → **REVIEW** (keep local or
re-commit as docs; no code impact).

### Blackbox (HEAD `025cb12` — 4 files still `M`, prior sessions, NOT this mission)
| File | Diff vs HEAD | Inferred source/purpose | Test needed | Decision |
|---|---|---|---|---|
| `blackbox/cli.py` (+272/−) | Phase-3 parser integration (adapters, `--strict`, logging, statuses) | `pytest` suite + schema/R1R2 checks | **REVIEW** (needs owner sign-off + `npm`/python full suite green) |
| `blackbox/languages.py` (+5/−) | parser spec tweak | language matrix test | **REVIEW** |
| `blackbox/report_md.py` (+30/−) | report format | report smoke scan | **REVIEW** |
| `README.md` (+17/−) | docs | n/a | **KEEP** (docs) |
| ~25 untracked docs (`RESEARCH_REVIEW_AGENT.md`, `PHASE_2_1_*`, `TERMUX_*`, …) | prior sessions' research | archive or commit decision | **REVIEW** |

No commit/revert/reset/cherry-pick performed. Merging the two agents' changes is **already
partially done by the orchestrator** (`4e01cab`); this report documents, not alters, that fact.

---

## 4. TASK 4 — Sidecar triage (REPORT ONLY — no deletions/merges)

**Population at assessment:** 5 329 conflict sidecars total
(4 947 container `*.conflict-*` + 382 bridge). Direct sampling (this round):

| Class | Definition | Count evidence | Decision |
|---|---|---|---|
| **Duplicate** | byte-identical hash shared by ≥2 sidecars (same source version sidecar'd repeatedly) | 200-file sample → 15 distinct hashes (max group 35) | Keep-first-by-hash; later copies droppable **only after approval** |
| **Valid (first-generation)** | `name.conflict-HHMMSS` whose `hash` matches its twin-at-creation (divergence snapshot) | nesting-count excludes them | Preserve as evidence; not auto-resolvable |
| **Conflicting (nested chain)** | `.conflict-X.conflict-Y…` (self-generated by loop) | **4 152 nested** (78%) | Freeze (no further ingestions post-fix); resolve by choosing current twin, not by timestamps |
| **Orphaned** | twin file missing/deleted, or no bridge twin | subset (count pending per-file twin check — `twin_for` coverage logged) | Preserve + mark; do not merge |
| **Corrupted** | unreadable/non-UTF-8/empty | sample hash failures: 0/200 `ERR` observed | Quarantine pending |
| **Unverified** | never hashed vs baseline (majority) | remaining | Keep un-decided until twin/baseline mapping done |

**Reconciliation plan (proposed, not executed):**
1. Inventory every sidecar → `(base_file, twin_hash, sidecar_hash, generation, i-refs)`.
2. Group by `sidecar_hash` (dup collapse candidate), then by `base_file` (conflict chains).
3. For each conflicted base: adopt newest **hash-verified** twin as canonical; keep all sidecars
   (no deletion without separate approval).
4. Orphans → move to `quarantine/` (outside sync surface, inside `/tmp`, with hash manifest).
5. Corrupt/unverified → hold in quarantine pending oracle/corpus check.

No sidecar was deleted, rewritten, or merged this round; originals preserved (counts above).

---

## 5. Actual file changes in THIS round

| File | Change |
|---|---|
| `/root/sovereign/tests/test_de_loop.py` (new) | de-loop regression test (Task 2 §6) |
| `/tmp/bridge-backups/forensic-task1-001/audit.jsonl.orig` | forensic identical copy (SHA-256 `84cdf053…`) |
| `research/audits/next_phase_controlled_report.md` (this report) | Task 1–4 unified evidence |

No edits to `bridge.py`/`watcher.py`/Blackbox/engines beyond the previously authorized
de-loop (this round reused the verified state; only the test was added).

---

## 6. Tests & evidence

- `test_de_loop.py → DE-LOOP REGRESSION: PASS`
- 5-minute soak: sidecars delta **0** (both trees), `.backups/` absent, watcher ticks advancing.
- Forensic math: 409 ✓ vs 408; 410 ✓ vs 408, ✗ vs 409-in-file; 411 ✓ vs 410-in-file (single break, no cascade).
- `git status`: bridge clean-ish except this report's commit note; Blackbox `M×4` unchanged.

**Remaining risks:** (a) audit history FAIL until a migration disposition is approved; (b) 5 329
sidecars unreconciled; (c) orchestrator + auditor share the bridge tree (concurrent-actor race
noted in Task 1). Guardian wiring and all new development remain **postponed** pending your approval.
