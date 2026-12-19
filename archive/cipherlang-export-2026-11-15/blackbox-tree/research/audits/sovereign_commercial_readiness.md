# Sovereign Commercial Readiness

**Date (UTC):** 2026-11-07 · **Assessor:** Termux-side auditor/synchronizer (container-side Carat execute)
**Release under assessment:** `bridge/releases/blackbox/v1.0/blackbox-v1.0.tar.gz` (authored by the authorized orchestrator session; auditor did not repack to avoid clobbering).
Statuses: **PASS / PARTIAL / FAIL / NOT PERFORMED** (only).

---

## A. What this report is (and is not)

- **Is:** an evidence-backed readiness assessment of the packaged `blackbox-v1.0` artifact +
  the sovereign bridge that carries it.
- **Is not:** a "commercial release declaration". The audit chain below is **FAIL**; a v1.0
  tarball exists and verifies, but the pipeline carrying it is not yet at commercial bar.
  The label `v1.0` is the packager's version tag; this report does not re-badge it.

---

## B. Release artifact verification (evidence)

```
$ cd bridge/releases/blackbox/v1.0 && sha256sum -c blackbox-v1.0.tar.gz.sha256
blackbox-v1.0.tar.gz: OK  (rc=0)
sha256 file content: 421cd766ee0b9ee26ad8334d1612e9ae7f4de8cd6d26e40ca10f79b872af5c9c  blackbox-v1.0.tar.gz
$ tar -tzf blackbox-v1.0.tar.gz   → 24 entries (blackbox-v1.0/blackbox/… 23 files)
```

| Claim | Verdict |
|---|---|
| Tarball exists (134 KB-scale, host-visible on `/sdcard/sovereign-bridge`) | **PASS** |
| SHA-256 authenticates (independent `sha256sum -c` → `OK`) | **PASS** |
| `src/blackbox/cli.py` freshness | **FAIL (stale)** — release `src/cli.py = 839d8623…` ≠ container root `/root/projects/Blackbox/blackbox/cli.py = cd107fd0…` (packager used the bridge snapshot tree, not the current root; 4 bridge-snapshot files diverge from root: `cli.py, languages.py, adapters/base.py, adapters/registry.py`) |

**Finding B1 (confirmed):** the v1.0 tarball is a **bridge-snapshot cut**, not a fresh package of
`/root/projects/Blackbox`. Re-packaging was **deliberately not done** (would clobber the orchestrator's
artifact). Any "v1.0 = latest root" claim is false today.

---

## C. Sovereign fabric readiness

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| C1 | Fabric receive→dispatch→execute→archive | **PASS** | 34 tasks, 25 done, 31 archived `results/*.json` (`verified:true`); processes alive (PIDs 24356–24360) |
| C2 | HMAC / mandates / policy | **PASS** | Task-1 diagnostic §3; fahs scope regex + researcher allow-list + tier gate all enforced; policy file frozen |
| C3 | Self-loop de-loop (Task 2) | **PASS** | `.backups` + `*.conflict-*`/`*.container-*` + `__pycache__` excluded from `SPECS`/`sync_in`/`snap`; bridge `.backups/` relocated to `/tmp`; post-fix: nesting sidecars = 0, no `.backups/` recreation, `snap()→251 keys, 0 sidecars`; watcher ALIVE (PID 7743), `last_loop` advancing |
| C4 | Audit chain integrity | **FAIL** | `soval verify` → `break at step 410` (rc 1); full scan: exactly 1 break, dup `i=409`, missing `i=410` (566 → 5410 records at assessment time; lock installed, forward-only) |
| C5 | Watcher stability | **PARTIAL** | Ticking + stable post-fix; 4 923 historic sidecar files in container trees (loop damage, preserved); 382 sidecars in bridge tree (preserved, excluded from sync); reconciliation not attempted (later task) |
| C6 | Guardian & ally registry | **PARTIAL** | `guardian/` now SPECS-tracked; `external_manifest.json` exists (orchestrator, `allies:[Blackbox]`, `fingerprint c048f044…`, `core_files 146`); `external_projects/` still absent; guardian copies still divergent (container `4e3f1000…` vs bridge `3ce93e3f…` — bridge newer) |
| C7 | Git disposition | **PARTIAL** | Bridge repo: second-actor staging of 170 files + `M×8` (this mission's repairs, backed up); no orchestrator commit yet at assessment; sync-out commit requested (see §E) |
| C8 | Blackbox functional | **PARTIAL** | Container root: full suite `.venv` rc 0 with `TREE_SITTER: OK`; bridge snapshot + system-python: FALLBACK mode (graceful). Bridge tree 184 files vs 165 manifest entries (extras are caches) |

---

## D. known limitations (not hidden)

1. **Audit FAIL blocks "commercial" bar.** No tarball integrity can compensate for a broken
   audit trail on the carrying pipeline. Disposition (accept-break vs re-genesis) is a human decision.
2. **v1.0 source is stale** vs `/root/projects/Blackbox` (Finding B1). Fresh repack required
   before any "release = latest" statement.
3. **Sidecar residue (4 923 + 382)** is preserved history. The loop is stopped; the residue is not
   reconciled (a later triage task, plan §10-4 of the diagnostic report).
4. **Termux-app proof still outstanding.** All runtime evidence is container-side; guardian's
   `verify-blackbox` surface exists only in the bridge copy of the guardian (post-dates the
   container copy). Termux-side execution remains operator-run.
5. **Tree-sitter absent under system python** (present in `.venv`). Demo-corpus functionality
   is unaffected; strict/AST quality needs `.venv` or an install (not performed; out of scope).

---

## E. Release action taken (this session, authorized)

1. **Task 2 de-loop fix** committed to code (`bridge.py` SPECS + `sync_in`/`snapshot`/`is_excluded`
   + `.gitignore`; `watcher.py` `snap()`), guardian added to `SPECS`
   (fix authored in `/root/sovereign/bridge/`; backups in `/tmp/bridge-backups/pre-task2-*`).
2. **No repack, no revert.** Orchestrator's `releases/blackbox/v1.0/` artifacts preserved and
   verified (§B) rather than overwritten.
3. **This report** written to `/root/projects/Blackbox/research/audits/sovereign_commercial_readiness.md`
   and copied to `/sdcard/sovereign-bridge/research/audits/` for Termux reading.
4. **Force `sync-out`** per directive: `python3 bridge.py out` (MemAvailable 2055 MB ≥ floor 800 MB)
   — copies SPECS (0-clobber: diverged host files parked as sidecars), updates `.bridge-state.json`,
   `git add -A` + commit on the bridge repo. Commit hash and content summary below.

**Commit (sync-out):** `4e01cab` “sync-out 2026-11-07 23:31:23 copied=0 total=34”
(7 files, +493/−509 incl. this report, `fabric.template.json`/`soval.py` empty-sidecar
markers and preserved host `fabric.ts`/`guardian` sidecars). Prior tree commit `43543f9`
“sync-out 23:10:24 copied=383 total=415” (orchestrator's; pre-fix sidecar-inclusive).
Bridge git status after: **clean (0 entries)**. Root-cause notes: (1) `.backups/` + `*.conflict-*`/
`*.container-*` + `__pycache__` now excluded from `SPECS`/`sync_in`/`snap` — sidecar nesting = 0,
no `.backups/` recreation in the 5-minute window; (2) `sync_in` crash on missing `__pycache__`
sidecar parent fixed (skip `__pycache__` + `mkdir` before sidecar copy); loop exceptions
(most recent 23:26:24) have stopped post-fix; (3) `guardian/` added to `SPECS` (sync direction
authorized; diverged bridge copy preserved via `*.container-*` sidecar, not overwritten).

---

## F. Final verdict

**Overall: NOT READY for "commercial v1.0" declaration — artifact integrity PASS, pipeline FAIL.**

- The tarball you can read on Termux **exists and authenticates** (`OK`).
- The fabric **works end-to-end**, the **loop is fixed**, and the ecosystem (guardian, manifest,
  releases/, sandboxes/) is **architecturally coherent**.
- What blocks a commercial bar is **audit-chain FAIL (C4)** + **stale v1.0 source (B1)** —
  both fixable in one short task each (migration disposition; fresh repack from
  `/root/projects/Blackbox` with index regeneration), after which a re-issue of this report
  can certify `v1.0` cleanly.

*TRUST MUST BE PROVEN. Here the proof is: PASS on the artifact, FAIL on the ledger — the ledger wins.*

## Known Limitations (post Django 1.11 validation)

1. **global-state is opt-in only** (`--allow-global-rewrite`). Default behaviour is
   **warn, do not rewrite** — the dataclass encapsulation is syntactically valid but
   semantically unproven for `__all__`/class-level references.
2. **Percent-format → f-string** is limited to single-verb strings with simple identifiers;
   multi-verb or format-spec strings are kept verbatim (warned). Zero-padding (`%02d`) is
   preserved as a literal (not semantically expanded).
3. **Scan batching:** `scan` now processes files in batches of 100 with `checkpoint.json`
   in the outdir, and `--max-files` caps runs. The whole Django tree still needs >300 s of
   scan-graph time; chunked/direct-pipeline measurement is the realistic path.
4. **Modernization ≠ full semantic equivalence.** `py_compile` proves syntax only; runtime
   behaviour of rewritten code is unverified (not measured per-file).
5. Metaclass/descriptor and unknown-regex classes remain **escalated** (see
   `research/escalations/`); they are never silently coerced.
