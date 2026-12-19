# Task 1 — Source of Truth (2026-11-07 ~23:33 UTC, re-probed)

**Scope:** Task 1 ONLY. Read-only inventory; no merges, no deletions, no commits.
Tasks 2–12 NOT started. Awaiting approval before Task 2.
Statuses: PASS / PARTIAL / FAIL / BLOCKED / NOT PERFORMED.

**Note on prior state:** an earlier authorized session already executed a de-loop + sync-out
(bridge commits `43543f9` (orchestrator 23:10) and `4e01cab` (auditor 23:31)). This report
re-states truth **as-found now**; the earlier `task1_source_of_truth.md` remains as historical
evidence.

## 1. Authorized sync surface (bridge.py SPECS, 7 entries after Task 2)

| dst | src | excludes |
|---|---|---|
| `Aimove/` | `/root/projects/Aimove` | `.aimove .git node_modules .backups __pycache__` |
| `fahs/` | `/root/sovereign/fahs` | `__pycache__ .backups` |
| `researcher/` | `/root/sovereign/researcher` | `__pycache__ .backups` |
| `agent_kit.py` | `/root/sovereign/agent_kit.py` | `.backups` |
| `tools/soval.py` | `/root/sovereign/tools/soval.py` | `.backups` |
| `config/policy.yaml` | `/root/.config/sovereign/policy.yaml` | `.backups` |
| `guardian/` | `/root/sovereign/guardian` | `__pycache__ .backups` |

Self-generated artifacts (`*.conflict-*`, `*.container-*`, `__pycache__`, `.backups/`) are
excluded from sync-in, sync-out, and watcher snap (Task 2 fix — verified).

**Outside the surface (filesystem-placed, not sync-tracked):** `Blackbox/`, `download_app/`,
`research/`, `external_manifest.json`, `papers/`, `releases/`, `sandboxes/`, `audit/`.
Registration for allies is via `external_manifest.json` (see §3), not via `.bridge-state.json`
(`last_out` = 31 entries, SPECS-only).

## 2. File identity (live `/root` vs bridge `/storage/emulated/0/sovereign-bridge`)

| File | Live | Bridge | Verdict |
|---|---|---|---|
| `agent_kit.py` | `997ee56a…` | `997ee56a…` | PASS — identical |
| `fahs/aimove_worker.py` | `ef630505…` | `ef630505…` | PASS |
| `fahs/cli.py` | `fc4031ee…` | `fc4031ee…` | PASS |
| `researcher/aimove_researcher.py` | `6e98b934…` | `6e98b934…` | PASS |
| `tools/soval.py` | `d589c704…` (lock-only) | `652a9b7c…` (lock + FUSE-ENOSYS fallback) | **FAIL — diverged; bridge newer (orchestrator)** |
| `Aimove/src/cli.ts` | `769765fe…` | `769765fe…` | PASS |
| `Aimove/src/fabric.ts` | `4c494e62…` | `bd7f26e9…` (orchestrator: `sovereignRootFrom` + injected `SOVEREIGN_ROOT`) | **FAIL — diverged; bridge newer** |
| `Aimove/src/agent.ts/sign.ts/types.ts`, `bin/aimove.mjs` | — | — | PASS — identical |
| `guardian/aimove_guardian.py` | `4e3f1000…` (16 581 B, 21:33) | `3ce93e3f…` (20 446 B, 22:56) | **FAIL — diverged bidirectionally; bridge newer, includes `verify-blackbox` CLI** |
| `config/policy.yaml` (`~/.config` ↔ bridge) | `04cb7b51…` | `04cb7b51…` | PASS — frozen, identical |

## 3. Ally registration (corrected vs earlier finding)

`/storage/emulated/0/sovereign-bridge/external_manifest.json` **NOW EXISTS** (v1, 632 B) —
created by the orchestrator at `2026-11-07T22:57:09Z`:

```json
{"version":1,"allies":[{"name":"Blackbox","bridge_path":"Blackbox","role":"modernizer",
 "mandate":["modernizer"],"stacks":["python","typescript"],
 "fingerprint":"c048f044…","core_files":146,"bytes_scanned":480358}],
 "policy":"T0 metadata-only absorption; fingerprints = SHA-256 over core files"}
```

**Verdict: PASS for Blackbox ally registration; `external_projects/` path in guardian code is
still absent** (registration is filesystem-based at `bridge/Blackbox/`, guardian's
`bridge/external_projects/` scan target does not exist — design debt, not an outage).

`releases/` contains **two** tarball generations: `v1.0` (verified `sha256 OK`, `421cd766…`)
and `v1.0-rc1` (present, not re-verified this round).

## 4. Blackbox identity

| Tree | State |
|---|---|
| `/root/projects/Blackbox` (git `025cb12`) | `M` ×4 (`README.md`, `blackbox/cli.py` +272, `blackbox/languages.py`, `blackbox/report_md.py`) + ~25 untracked docs. `.venv` Python 3.12.3 + `tree_sitter 0.26.0`; suite 75/75 `OK`. **Owner:** prior Blackbox sessions; **untouched this round.** |
| `bridge/Blackbox/` (git `4e01cab`, committed) | **4 files diverge from root** (`adapters/base.py`, `adapters/registry.py`, `cli.py`, `languages.py` — root newer; bridge is the stale snapshot the v1.0 tarball was cut from). `SHA256SUMS` 165 OK on manifest entries; tree 184 files (caches). **Owner:** orchestrator ingestion + commit. |

**Architectural relationship (actual):** Blackbox shares **no code** with sovereign core
(`grep aimove` in both trees = 0 hits); coupling is filesystem co-location + guardian
fingerprint registry (`external_manifest.json`). Any stronger claim is **unsupported**.

## 5. Runtime identity

| Process | PID | State |
|---|---|---|
| fabric | 24340 | up `127.0.0.1:4747`; `scout([]) builder([build]) fahs-worker([fahs]) researcher([research])` all idle |
| watcher | 7743 | ALIVE, ticks advancing; `.backups/` absent from bridge; snap keys = 251 (sidecars excluded) |
| audit | — | 5 445 records; `soval verify` → `break at step 410` (rc 1). **Single break**, dup `i=409`, missing `i=410`; lock live forward-only |
| sidecars | — | **4 947** container + **382** bridge (historic loop accumulation; pre-fix nesting stopped; delta now single-digit per settle window) |
| env | — | Python 3.12.3 (system + `.venv`), Node v24.21.0, `.venv` `tree_sitter 0.26.0` |

## 6. Git state

- Bridge (`4e01cab`): **1 dirty file** — `M research/audits/sovereign_commercial_readiness.md`
  (auditor post-commit section edit; superseded wording is preserved in the prior commit).
- Blackbox (`025cb12`): `M×4` + untracked docs (prior sessions).
- Aimove (`a58da72` sync-in 21:48): `M` ×4 (incl. tracked `.aimove/fabric.json`) + loop-era
  conflict sidecars at repo root (untracked). Sync-in commits are `bridge.py`'s own design.
- **No git writes this round** (read-only probes: `status/log/sha256sum/curl GET` only).

## 7. Backups / standing escalation rule

Backups (all preserved, none deleted): `/tmp/bridge-backups/20261107T212810Z/`,
`…/bridge-repo/20261107T212810Z/`, `…/bridge-repo-backups/`, `…/bridge-loop-backups/`,
`…/pre-task2-*`, plus bridge-tree `.backups/` history **in git** (`43543f9`).

**Standing rule (operator instruction):** "if analysis of tools/system finds no immediate
solution, ask the guardian to supply what suits its state (Blackbox included)." Recorded as
the escalation path for Tasks 2–6 blockers; **not triggered** in Task 1 (no repair attempted).

**Task 1 gate: PASS.** Tasks 2–12 gated and NOT started — awaiting approval for Task 2
(Runbook/ops-map; no new background services before the design is approved).
