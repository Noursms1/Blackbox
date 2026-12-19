# Next-Phase Diagnostic Report — Sovereign Bridge / Aimove / Blackbox

**Mode:** Diagnostic only (this phase modifies **nothing** except this report).
No project file edits, no deletions, no audit rewrites, no new manifests, no git commits,
no dependency installs, no permission changes.
Names/paths below are as-found on 2026-11-07 UTC (container `HOME=/root`).
Statuses: **PASS / PARTIAL / FAIL / BLOCKED / NOT PERFORMED** (only).

---

## 0. Architecture as-found (correction to prior framing)

1. **Aimove is NOT an independent external project.** It is the fabric core shipped alongside
   sovereign workers (`agent_kit.py`, `fahs/`, `researcher/`, `tools/soval.py`, `config/policy.yaml`)
   and synced to the bridge as one unit (`Aimove/` + workers + policy = the 31-entry
   `.bridge-state.json last_out`). It must be treated as an **in-tree component**, not an allied
   third-party project.
2. **Blackbox is the allied project.** It enters the bridge as an **extracted archive subtree**
   (`Blackbox/`, from `download_app/blackbox-rc1.tar.gz`) with its own `SHA256SUMS` (165 entries)
   and ingestion audit (`research/audits/blackbox_ingestion_audit.md`). It shares **no Python
   imports** with sovereign core (verified: `grep -rl aimove` inside both Blackbox trees returns
   nothing). The claimed "Aimove integrated inside Blackbox" is therefore **NOT FOUND as code
   integration**; actual coupling is (a) filesystem co-location inside the bridge root,
   (b) the **guardian** integrity agent (`guardian/aimove_guardian.py`, see §5), and
   (c) future fabric-routed tasks (none submitted yet — `blackbox tasks: 0`).
3. **`external_manifest.json` is NOT required at the bridge root.** Authorship by the guardian
   (`aimove_guardian.py:51`) is `MANIFEST = ~/sovereign/guardian/external_manifest.json`
   (container-side, written by `scan-external`). The prior report's "external_manifest.json
   missing at bridge root" is therefore **a wrong-path observation, not a defect**. Actual status:
   the file **does not exist at either location** and `external_projects/` **does not exist
   anywhere** — `scan-external` has never successfully registered anything (it would log
   `scan-external: no external_projects dir at <bridge>/external_projects`). Blackbox lives at
   `bridge/Blackbox/`, **not** under `bridge/external_projects/`, so even a correct guardian run
   would not "register" it today. This is a **design gap**, not an operational failure (§6).

---

## 1. Component status (actual)

| Component | Status | Evidence (this session) |
|---|---|---|
| Fabric (node, 127.0.0.1:4747, PID 24340) | **PASS** | `GET /status → up, port 4747`; `GET /tasks`: 34 tasks (done 25 / failed 7 / queued 2); workers all alive (PIDs 24356–24360) |
| Scout / builder (JS agents) | **PASS** | Processes alive; `scout` 3 tasks done, `builder` 3 tasks done (historical); idle now |
| fahs-worker (python) | **PASS** | Alive; 11 tasks historically (done incl. `t_mw6xu79qchnru`, `t_mw6y59knuady4` with dossier + chain intact); mandate `["fahs"]` |
| researcher (python) | **PASS** | Alive; 12 tasks historically (done incl. `t_mw6xuz9nh4c93` → papers file); mandate `["research"]` |
| Task dispatch → execute → result | **PASS** (historical) | 25 `done` tasks with signed results; `results/` holds 31 archived `*.json` with `verified:true` |
| HMAC authorship | **PASS** (mechanism) / live forgery injection **NOT PERFORMED** | Unit + python compat proven previously; fabric reject branch code-verified (`fabric.ts:258–261`); no injection API exists |
| Mandate enforcement | **PASS** | Fabric `pickAgent` (tag coverage) + worker-side declines; foreign-tag probe `t_mw6xxb1m1tfgt` remains `queued, attempts 0` |
| Policy enforcement (fahs scope / researcher allow-list / tiers) | **PASS** | `curl evil.example.com --tag fahs` → `failed, attempts 3`, never executed; allow-host matrix correct; tier gate logged `MemAvailable 2138MB ≥ floor 800MB` |
| Audit chain | **PARTIAL → FAIL leg remains** | 566 records; tolerant verifier: **exactly ONE break** at line 410 (dup `i=409`, missing `i=410`); `soval verify` exit 1; forward lock installed |
| Watcher (`watcher.py loop`, PID 28486) | **PARTIAL** | ALIVE, ticks advancing (`22:36:56`), but 246 sidecars historic + `.backups/` re-created at `22:17` by `bridge.py` itself — loop vector persists, currently quiescent (0 new sidecars in last 10 min) |
| Bridge sync state | **PARTIAL** | 8 fixed files `M` (uncommitted); `Blackbox/`, `download_app/`, `research/`, `guardian/`, `audit/`, `.backups/` untracked; HEAD still `8df753d` (no commit since) |
| Guardian | **PARTIAL** | Two divergent copies (container `4e3f1000…` 16.6 KB, bridge `7c014c1c…` 20.1 KB); `scan-external`/`audit-sigdb`/`worker` exist; `verify-blackbox` in docstring but not in `--help` surface (see §3) |
| Blackbox (bridge copy) | **PARTIAL** | 165/165 `SHA256SUMS` OK, unit tests rc=0, scan rc=0, but tree has **184 files** (19 extras) and runs **FALLBACK** under system python |
| Blackbox (root/container copy) | **PASS** | `.venv` has `tree_sitter 0.26.0`; full suite rc=0 with `TREE_SITTER: OK`; 4 uncommitted diffs + untracked research docs (§7) |

---

## 2. Fabric liveness vs real task execution (items 2–3)

**Fabric is not merely "up"** — it demonstrably receives, dispatches, executes, and archives:

- **Live:** `/status` → `up, queueSize 2`; agents `scout([])`, `builder([build])`,
  `fahs-worker([fahs])`, `researcher([research])` all `idle` (post-hello).
- **History:** `/tasks` = 34 total, `Counter(done:25, failed:7, queued:2)`,
  `Counter(researcher:12, fahs-worker:11, scout:3, builder:3, None:5)`.
- **Process truth (not just `idle`):** `ps aux` shows fabric PID 24340 + 4 worker processes
  spawned by the fabric (`agent.ts --name scout/builder`, `aimove_worker.py`,
  `aimove_researcher.py`) — they are **running processes**, not config rows.
- **Result receipts:** `.aimove/results/*.json` (31 files) with `verified:true`; e.g.
  `t_mw6xu79qchnru → fahs-worker → /root/sovereign/reports/…/dossier.html (score 10/100)`.
- **Queued probes are by design:** `t_mw669nlutu39w (tag final)`, `t_mw6xxb1m1tfgt (tag
  no-such-capability)` stay `queued, attempts 0` — a tag no agent mandates is **never**
  executed (sovereignty proof). This is correct behaviour, not a backlog bug.

**Verdict: PASS** on receive→dispatch→execute→sign→archive. No new task was submitted in this
diagnostic phase (submission would write `tasks.json` + audit — prohibited here); historical
receipts are the evidence.

---

## 3. HMAC / mandates / policy review (item 4)

- **HMAC (sign.ts ↔ workers):** `sign.ts: hmac()→HMAC-SHA256`; `fabric.ts:252–261`
  reconstructs `JSON.stringify({taskId, ok, output, finishedAt})` and `verify()`-rejects with
  event `result signature rejected` + `return`. Python `agent_kit.py:sign()` / `aimove_worker.py:sign()`
  produce byte-identical payloads (`separators=(",", ":")`, `ensure_ascii=False`) — proven equal
  to manual HMAC last phase (64-hex). **No weakening shipped.** → PASS.
- **Mandates:** fabric `pickAgent()` (`fabric.ts:366–377`) requires `tags.every ∈ capabilities`;
  workers hard-decline outside (`aimove_worker.py:97–101`, `agent_kit.mandate_ok`).
  Double-sided. → PASS.
- **Policy scope:** fahs regex `re.fullmatch(r"\s*fahs\s+(analyze\s+)?(\S+)\s*", command)`
  (`aimove_worker.py:113`); researcher `allow_host()` + redirect guard (`aimove_researcher.py:52–71`),
  fail-closed on non-https / non-allow-listed; tier floor from `policy.yaml t2_min_free_mb`.
  `policy.yaml` itself **unmodified** (still `rootless`, allow `api.semanticscholar.org, arxiv.org,
  github.com`, gates `ask`). → PASS.
- **Gap noted (not a live defect):** guardian docstring promises `guardian verify-blackbox` but
  `--help` lists only `worker|audit-sigdb|scan-external` — the Blackbox strict-verification CLI
  surface is documented but absent from the live `aimove_guardian.py`. See §6.

---

## 4. Watcher / 8-file conflicts / 246 sidecars (item 5)

- **Watcher is ALIVE and ticking** (PID 28486, 10 s interval, `ticks-last 22:36:56`,
  `MemAvailable 2138MB ≥ floor OK`). No new sidecars in the last 10 min (0 of 246 fresh) —
  currently **quiescent, not in a tight loop**.
- **But the loop vector persists:** `bridge.py` sync-in creates backups **inside the watched
  tree** (`/storage/emulated/0/sovereign-bridge/.backups/20261107T221717Z/{cli.ts,fabric.template.json,fabric.ts}`
  reappeared at 22:17 after this session's cleanup moved the prior set to `/tmp`). The watcher
  `snap()` includes `.backups/…`, so every bridge sync-in perturbs its own snapshot → divergence
  → sync-in → more conflicts (audit `bridge-in summary adopted=0 conflicts=207` at record 564).
  Moving backups post-hoc is **whack-a-mole** while `bridge.py` still writes them under the watched root.
- **246 sidecars** are `*.conflict-*` files in `/root/sovereign/**` + `/root/projects/Aimove/**`
  from `both sides changed` detections on the **8 still-uncommitted files** (README, cli.ts,
  fabric.ts, agent_kit, aimove_worker, fahs/cli, researcher, soval). They are **unreconciled
  history**, not active loop output. `adopted=0` (nothing silently overwritten — safety held).
- **Verdict: PARTIAL.** Stability today is empirical (25 s zero-delta, 10-min zero-fresh), but
  the architecture still guarantees re-churn on the next bridge sync-in until backups move out
  of the watched tree at the source (`bridge.py` fix) and the 8 `M` files get a disposition
  (commit / adopt / sidecar-resolution) — all **human/stop-gated** decisions (§9).

---

## 5. Audit chain — full review (item 6)

Tolerant full-chain verifier (this session, 566 records):

```
breaks: [(line 410, i_field 409, kind shutdown)]   ← exactly one break, full scan
dups:   [409]
missing: [410]
```

- The break is the **lock-free race** already diagnosed: `decline(i=409)` and `shutdown(i=409)`
  both chained on record 408's hash; the later record's `h` validates only against 408, not
  against 409-in-file order. Every **later** record chains correctly on its in-file predecessor
  (no cascade) — the chain is "one bad link", not "everything after is unverifiable".
- **Lock is live:** `tools/soval.py:_locked_append` (`fcntl.flock(LOCK_EX)`, recompute under lock;
  shown §3.1 of recovery report). New appends after `20261107T212810Z` are serialized
  (watcher + 4 workers co-appending for 250+ records without a second break — strong negative evidence).
- **History preserved:** no rewrite performed; `.lock` file at `bridge/audit/audit.lock` (0 B,
  22:19) is the lock's side effect of a bridge-rooted `SOVEREIGN_ROOT` run — untracked by design.
- **Verdict: PARTIAL** (mechanism PASS; integrity FAIL until migration disposition).

---

## 6. Aimove ↔ Blackbox integration mechanism (item 7)

**As-found (no invention):**

| Claimed link | Found? |
|---|---|
| Python import / call from Blackbox into Aimove | **NOT FOUND** (`grep aimove` across both Blackbox trees: 0 hits) |
| Fabric task with a blackbox command | **NOT FOUND** (`blackbox tasks: 0` in 34-task history) |
| Docs describing integration | **NOT FOUND** outside `sovereign_bridge_autonomous_recovery.md` (this mission's own report) |
| Filesystem co-location (bridge root) | **FOUND** — `bridge/{Aimove,Blackbox,download_app,research,guardian}/` |
| Integrity coupling via guardian | **FOUND (partial)** — guardian docstring's "HIGH-SECURITY ASSET Blackbox" + `scan-external`/`external_projects` design, but `external_projects/` does not exist and `verify-blackbox` is absent from `--help`; guardian copies diverged (`4e3f1000…` vs `7c014c1c…`) |
| Contract surface (HMAC + stdio protocol still generic) | **FOUND** — workers remain sovereign, fabric-agnostic (no Blackbox tags) |

**Verdict: FAIL as "integration", PARTIAL as "co-location".** Blackbox is *hosted beside* Aimove,
not *integrated into* it. Operational integration (fabric submitting blackbox scans, guardian
verifying Blackbox on every sync) is **designed in guardian docstrings but not executed**: no
`external_projects/`, no `external_manifest.json` at either path, no `verify-blackbox` CLI.
The correct next step is **wiring + proof** (§10 tasks 12–14), not re-merging code.

---

## 7. Blackbox — real defects vs environment constraints (item 8)

**Container tree (`/root/projects/Blackbox`, git `025cb12`):**

- Modified: `README.md | blackbox/cli.py (272-line change) | blackbox/languages.py | blackbox/report_md.py`
  (279 ins / 45 del) + **~25 untracked research docs** (`RESEARCH_REVIEW_AGENT.md`, `PHASE_2_1_*_*.md`,
  `TERMUX_*.md/sh/py`, …). Owner: prior Blackbox work sessions (not this mission — this mission
  **did not touch Blackbox**). The diff is uncommitted ⇒ no release hash can be asserted.
- **PASS:** full suite `.venv … unittest discover` → rc 0 with `TREE_SITTER: OK`
  (`.venv` pins `tree_sitter 0.26.0`). No defect in this env.

**Bridge tree (`bridge/Blackbox/`, extracted RC1 snapshot):**

- 4 files **diverge from root**: `adapters/base.py`, `adapters/registry.py`, `cli.py`,
  `languages.py` (root is newer; bridge is the stale snapshot). No `.git` in bridge copy.
- `SHA256SUMS` 165 entries pass `sha256sum -c` (rc 0) but tree holds **184 files**
  (smoke-test `__pycache__` etc. — manifest doesn't cover generated extras; audit's "165 files"
  is stale as a tree count).
- Ingestion audit **PARTIAL**: extraction + isolation + archive-identity verified; smoke/unit
  claims hold; "all tests PASS" was with **system python** (fallback). Real impact §8.

**Confirmed defects (code, not env):**
- **D1 (P0):** Bridge snapshot stagnation — 4 core files behind root + uncommitted root diff ⇒
  any "Blackbox is X" claim must name **which tree**. File: `bridge/Blackbox/blackbox/{cli,languages}.py`
  vs `blackbox/{cli,languages}.py`.
- **D2 (P1):** No tree coverage for generated extras — `SHA256SUMS` doesn't include (and shouldn't
  include) `__pycache__`, but "165 files" framing overstates precision. Reporting precision bug.
- **D3 (P1):** Guardian/Blackbox contract absent (`verify-blackbox` missing) — integrity automation
  claimed by docstring, not executable.

**Not defects (environment):**
- Fallback under system python is **graceful degradation by design** (`registry.py:31`
  "Fallback (when allowed) is always visible"), not data loss or crash.

---

## 8. FALLBACK vs Tree-sitter (item 9)

- **System python:** `tree_sitter: None` → `parser_status=FALLBACK|STRICT_BLOCKED`,
  `methods: REGEX` (scan smoke rc 0; `--strict` blocks fallback by design).
- **`.venv` (project pin):** `tree_sitter 0.26.0` → `parser_status: OK`, `methods: TREE_SITTER`.
- **Effect of absence:** modern-language symbol extraction falls back to regex tables
  (coarser, documented); legacy `samples/demo` targets (COBOL/VB6/ASP/Delphi/Fortran/FoxPro)
  scan **successfully** in fallback (19 units legacy). No capability relevant to the
  demo corpus is lost; tree-sitter matters for modern AST fidelity + `--strict` builds.
- **No install is recommended in this diagnostic** (no assumed need — verdict on environment
  constraint, not a bug). Installing is a separate human-approved decision (§9).

**Verdict: PARTIAL** (Blackbox works without it; strict/AST quality needs it).

---

## 9. Git ownership (item 10)

| Change | Owner / cause | Disposition needed |
|---|---|---|
| Bridge `M` ×8 (README, cli.ts, fabric.ts, agent_kit, aimove_worker, fahs/cli, researcher, soval) | This mission (§3 repairs, this session) — backed up to `/tmp/bridge-backups/…` | Commit / adopt decision (human) |
| Bridge `??` `.backups/20261107T221717Z/`, `Aimove/fabric.template.json`, `Blackbox/`, `download_app/`, `research/`, `guardian/`, `audit/audit.lock`, `tools/__pycache__/` | Watcher/bridge auto-artifacts + this mission's template + ingestion session of 2026-11-06/07 | Triage (human) — note `.backups` will recur until `bridge.py` writes outside watched tree |
| Bridge `guardian/aimove_guardian.py (7c014c1c…)` vs container `(4e3f1000…)` | Divergent hand-placed copies (neither synced — `guardian/` outside `SPECS`) | Unify source-of-truth (human) |
| Blackbox `M` ×4 (cli/languages/report_md/README) | Prior Blackbox sessions (pre-existing, not this mission) | Review + commit decision |
| Blackbox `??` ~25 research/termux docs | Prior Blackbox sessions; never committed | Archive / commit decision |
| Audit chain break @410 | Pre-existing race, live-reproduced this program | Migration disposition (human, §10 task 8) |

No commit/reset/clean was performed this phase; HEADs unchanged
(`025cb12` Blackbox; `8df753d` bridge).

---

## 10. Dependencies & sequencing, repair ownership, plan

### Dependencies (topological order)

```
A. Source-of-truth decisions (human) → B. Watcher/bridge de-loop → C. Audit disposition
→ D. Fabric proof-run (fresh, attested) → E. Guardian/Blackbox wiring → F. Blackbox repair plan
```

- **Aimove can self-perform:** isolated proof runs; fencepost rereads; lock verification on new
  appends; watcher-quiescence measurement; template/config dry-runs; idempotent re-verification
  (`sha256sum -c`, `npm test`, `.venv unittest`). All read- or /tmp-write-only.
- **Human approval required:** any `bridge.py out/in` with commit; watcher restart/stop policy;
  audit re-genesis/migration; sidecar resolution (adopt/discard); `pip install tree-sitter` (or
  `pkg`); package signing/repackaging; moving `Blackbox/` under `external_projects/`;
  unifying guardian copies; deleting `*.conflict-*` (history).

### Triage plan (small, testable — stop-gated at each gate)

| # | Task | Test (exit criteria) |
|---|---|---|
| 1 | **Source-of-truth table**: name canonical copy for each file (bridge vs `/root`) incl. guardian + Blackbox 4-file divergence | Table reviewed; zero `M` ambiguity |
| 2 | Fix `bridge.py` backups to write **outside** watched tree (or `snap()`-exclude `.backups/` gitignored) | One bridge sync-in cycle emits **no** `.backups/` under bridge; watcher snap-stable across 3 ticks |
| 3 | Disposition the 8 `M` files (single `bridge out` commit) + fresh `watch-state` | `git status` clean; watcher 60 s window: 0 new sidecars |
| 4 | Sidecar triage: inventory 246 by hash-group; adopt/discard per file with backup | Sidecar count → 0 with audit entries; no project data lost (backups verified) |
| 5 | Audit skeleton verification: full-chain validator report (this report's verifier) as `scripts/` tool | Validator emits the §5 result deterministically (1 break, dup 409) |
| 6 | **Proof-run**: fresh isolated fabric → submit fahs + researcher authorized tasks → wait done → verify results + chain-append | 2 `done` receipts; audit `i` monotonic across proof appends (lock proof in situ) |
| 7 | Watcher stability attestation: 5-min soak, sidecar delta + audit `i` monotonicity | 0 sidecars, 0 non-monotonic `i`, ticks 100% |
| 8 | **Audit migration decision** (human): accept-break vs re-genesis (documented tip) | Decision recorded; `soval verify` disposition matches chosen mode |
| 9 | Guardian unification: pick container or bridge guardian as canonical; mirror to other tree | Both hashes equal; `guardian --help` surface honest (docstring ≡ CLI) |
| 10 | Restore `verify-blackbox` CLI (or correct docstring) implemented against `Blackbox/SHA256SUMS` | `guardian verify-blackbox` → 165 OK / fail-closed on planted mismatch |
| 11 | Register Blackbox in guardian flow: either move to `bridge/external_projects/` **or** fix guardian's `ext_root` to `bridge/Blackbox/` | `external_manifest.json` exists with 1 entry (Blackbox fingerprint + stack FALLBACK) |
| 12 | Operational integration proof: fabric task executing `python -m blackbox scan` via a `blackbox` tag on a `builder`-style sandboxed agent | Task `done` with `FALLBACK`/`OK` status visible + result hash-chained |
| 13 | Blackbox repair plan execution (only after 1–12): reconcile 4-file divergence, `__pycache__` hygiene, uncommitted docs | Root + bridge hashes agree; `sha256sum -c` + `.venv unittest` green on both trees |
| 14 | Tree-sitter decision (human): install (allow-listed) or stay fallback | Either `TREE_SITTER: OK` smoke or documented fallback waiver |

### Stop rule honored

This report **stops here**. No Blackbox repairs, no integration wiring, no commits, and no
manifest creation were performed before attesting items 1–4. Awaiting approval of the §10 plan
(tasks 1–4 first: bridge safety + watcher de-loop, before any Blackbox work).
