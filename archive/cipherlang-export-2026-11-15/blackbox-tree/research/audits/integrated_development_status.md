# Integrated Development Status — Pre-Development Snapshot

**Timestamp:** 2026-11-08 UTC · **Mode:** read-only discovery, no source modifications this run.

## 1. Both projects — actual state

| Project | Path | HEAD | Branch | Dirty |
|---|---|---|---|---|
| Blackbox | `/root/projects/Blackbox` | `025cb129` | `master` | `M` ×4 + many `??` (adapters/ir/transpiler/knowledge_base/metrics docs) |
| Sovereign Bridge | `/storage/emulated/0/sovereign-bridge` | `3176c3e2` | `master` (via sync-out) | clean (sync-out committed) |
| Aimove fabric | `/root/projects/Aimove` | `a58da72` | `master` | `M` ×4 + sidecars |

Bridge advances because `bridge.py sync_out` commits per run (its own design, not `git commit` by operator).

## 2. Only-approved sync surface (SPECS)

`bridge.py SPECS` (7 entries): `Aimove/`, `fahs/`, `researcher/`, `agent_kit.py`, `tools/soval.py`, `config/policy.yaml`, `guardian/`. Exclusions include `.backups`, `*.conflict-*`, `__pycache__`.

## 3. Toolchains measured (not assumed)

Python 3.12.3 · Node v24.21.0 · OpenJDK 21.0.12.1 · PHP 8.3.6 · rustc 1.75.0 · Go 1.22.2 arm64

## 4. Integration surface (proven file-level couplings)

- `Blackbox/aimove_blackbox_worker.py` (mandate `modernizer`) and `aimove_llm_worker.py` (mandate `llm-modernizer`) live at Blackbox root — unverified by scheduler daemon (which itself only runs sandbox cycles today).
- `blackbox/knowledge_base/solved_cases.json` — 7 entries, populated by orchestrator (author unattested, provenance unknown).
- `external_projects/` does not exist; ally registration references `Blackbox/`.

## 5. Gaps identified (evidence-based, not theories)

| # | Gap | Evidence |
|---|---|---|
| G1 | Single-point audit break (seq dup) unmigrated | `soval verify` FAIL, single break |
| G2 | Guardian parity has no sync provenance | git untracked + identical hash since 08:02 UTC |
| G3 | `external_projects/` missing from guardian scan targets | `Aimove` untouched |
| G4 | global-state rewrite OPT-IN, semantic equivalence unproven | warn-only default + matrix design pending |
| G5 | Replay/nonce/idempotency unimplemented in Fabric | see security test matrix (Partial/Designed) |
| G6 | Untracked worker modules (`aimove_*_worker.py`) not gated by any manifest | git status `??` |

## Tasks running now (Parts 2–13)

- **P0:** Build standalone migration utility in `/tmp/p0_migrate/` (preserves v1, defines genesis, tests interruption) — report readiness.
- **P1:** Implement CSPRNG nonce + idempotency + single-use ledger on a **fabric-branch copy** in `/tmp` (`a58da72` tree cloned), full test matrix from sandbox design.
- **P2:** Guardian per-file comparator + `solved_cases` author attribution schema; run on disjunct copies only.
- **P3:** global-state regression suite in `/tmp` with baseline-vs-transformed matrix.
- **P4:** repro release builder in `/tmp/p4_release/` (include/exclude matrix, verify extraction, test extracted package).
- **Security:** isolated attack-test harness in `/tmp/sec_tests/` (path traversal, symlink, unicode, TOCTOU, prompt-injection, manifest tampering) — all read-only against production.
- **CV/Verification Ledger:** per-test record writer emitting mandatory fields (project/phase/task/test/lang/revision/env/command/ts/exit/status/output-sha256/artifact-sha256/agent/verification-method).
- **Change control:** no merge, no production migration, no real key usage, no history edits. All work lands as **reviewable patches** for human approval.

## Results (this run)

(World status of Parts 1–13 appended as tasks complete; see Git diff + test logs in commit history once approved.)
