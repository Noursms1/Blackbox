# Task 1 — Source of Truth Table (Sovereign Bridge / Guardian / Blackbox)

**Scope:** Task 1 ONLY. Read-only inventory. No merges, no deletions, no commits.
Tasks 2–4 NOT started. Awaiting human approval.
Statuses: PASS / PARTIAL / FAIL / BLOCKED / NOT PERFORMED.

## Active actor warning (concurrent modification detected)

While Task 1 probed (read-only), **bridge-tree files changed underfoot**:
`tools/soval.py` (bridge, 22:42, FUSE `ENOSYS` fallback added), `Aimove/src/fabric.ts`
(bridge, 21:53, `sovereignRootFrom` + injected `SOVEREIGN_ROOT`), `guardian/aimove_guardian.py`
(bridge, 22:56, 20 446 B, now lists `verify-blackbox` in CLI), and the bridge git index now
stages **170 files / 8 189 insertions** (Blackbox + research/audits). These edits are
**NOT from this session** (this session edited 21:49–21:58 and mirrored). A second actor
(agent/session) is actively working the bridge tree. All Task 1 hashes below are snapshots
at probe time (UTC 23:03–23:04); re-verify before trusting them in later tasks.

## Authorized sources (bridge.py SPECS — the only sanctioned sync surface)

| dst | src (authorized) | excludes |
|---|---|---|
| `Aimove/` | `/root/projects/Aimove` | `.aimove`, `.git`, `node_modules` |
| `fahs/` | `/root/sovereign/fahs` | `__pycache__` |
| `researcher/` | `/root/sovereign/researcher` | `__pycache__` |
| `agent_kit.py` | `/root/sovereign/agent_kit.py` | — |
| `tools/soval.py` | `/root/sovereign/tools/soval.py` | — |
| `config/policy.yaml` | `/root/.config/sovereign/policy.yaml` | — |

Anything outside these six is **not sync-authorized**: `Blackbox/`, `download_app/`,
`research/`, `guardian/`, `audit/`, `.backups/` (filesystem-placed, watcher-watched, git-untracked
or partially staged).

## Table A — Sovereign files (live ↔ bridge)

| File | Live hash | Bridge hash | Verdict |
|---|---|---|---|
| `agent_kit.py` | `997ee56a…` | `997ee56a…` | PASS — identical (this mission's mirror holds) |
| `fahs/aimove_worker.py` | `ef630505…` | `ef630505…` | PASS — identical |
| `fahs/cli.py` | `fc4031ee…` | `fc4031ee…` | PASS — identical |
| `researcher/aimove_researcher.py` | `6e98b934…` | `6e98b934…` | PASS — identical |
| `tools/soval.py` | `d589c704…` (lock, 21:58) | `652a9b7c…` (lock+FUSE fallback, 22:42) | **FAIL — DIVERGED** (second actor's bridge edit; live lacks FUSE fallback) |
| `config/policy.yaml` (`~/.config` ↔ bridge) | `04cb7b51…` | `04cb7b51…` | PASS — identical, content frozen |

## Table B — Aimove files (live ↔ bridge)

| File | Live hash | Bridge hash | Verdict |
|---|---|---|---|
| `src/cli.ts` | `769765fe…` | `769765fe…` | PASS — identical |
| `src/fabric.ts` | `4c494e62…` (21:49, this mission) | `bd7f26e9…` (21:53, second actor: `sovereignRootFrom` + env injection) | **FAIL — DIVERGED** (bridge carries second actor's improvement; live predates it; live git HEAD `a58da72 sync-in from bridge 21:48` adopted an earlier sync-in, not this one) |
| `src/agent.ts`, `src/sign.ts`, `src/types.ts`, `bin/aimove.mjs` | — | — | PASS — all identical |
| `Aimove/fabric.template.json` | present (live, this mission) | present (bridge, 23:01) | PARTIAL — template present on both, bridge copy newer timestamp |

## Table C — Guardian

| Copy | Hash / size | CLI surface | Verdict |
|---|---|---|---|
| `/root/sovereign/guardian/aimove_guardian.py` (21:33) | `4e3f1000…`, 16 581 B | `worker\|audit-sigdb\|scan-external` (no `verify-blackbox`) | PARTIAL — canonical per container history, but stale vs bridge |
| `/storage/emulated/0/sovereign-bridge/guardian/aimove_guardian.py` (22:56) | `3ce93e3f…`, 20 446 B | `audit-sigdb \| scan-external \| verify-blackbox` (docstring now true) | PARTIAL — newer, post-dates container copy; **not in `SPECS`** so no authorized direction |

**Neither copy is `SPECS`-authorized.** `external_manifest.json` exists at neither
`~/sovereign/guardian/` nor the bridge root; `external_projects/` exists nowhere.
(`MANIFEST = SOVEREIGN/"guardian"/"external_manifest.json"`, `guardian:62`.)

## Table D — Blackbox

| Tree | State |
|---|---|
| `/root/projects/Blackbox` (git `025cb12`) | `M` ×4 (`README.md`, `blackbox/cli.py +272`, `blackbox/languages.py`, `blackbox/report_md.py` — 279 ins/45 del) + ~25 untracked research/termux docs. `.venv` has `tree_sitter 0.26.0` → suite `TREE_SITTER: OK`. **Owner:** prior Blackbox sessions (not this mission). |
| `bridge/Blackbox/` | Extracted RC1 snapshot; **4 files diverge from root** (`adapters/base.py`, `adapters/registry.py`, `cli.py`, `languages.py` — root newer); `SHA256SUMS` 165 OK; tree 184 files. Bridge git index **staged** (`A`, 170 files total staged) by second actor — **not committed**. |
| `bridge/download_app/blackbox-rc1.tar.gz` | Intake copy; archive SHA-256 cited in ingestion audit. **Not in `SPECS`.** |

## Table E — Backups / state / runtime

| Artifact | Location | Status |
|---|---|---|
| Pre-repair live backups (9 files + audit snapshot) | `/tmp/bridge-backups/20261107T212810Z/` | PASS — complete |
| Pre-repair bridge backups (8 files) | `/tmp/bridge-backups/bridge-repo/20261107T212810Z/` | PASS — complete |
| Bridge-auto backups (moved) | `/tmp/bridge-backups/bridge-repo-backups/` (214601Z, 215729Z) | PASS |
| Bridge-auto backups (re-created, in watched tree) | `bridge/.backups/20261107T221717Z/` (cli.ts, fabric.ts, fabric.template.json, soval.py.bak) | **FAIL — loop vector alive** (Task 2 scope) |
| Audit chain | `/root/sovereign/audit/audit.jsonl` (566 rec, 1 break @410) | PARTIAL (Task 8 scope; untouched) |
| Sync state | `bridge/.bridge-state.json` (31 entries; no Blackbox/download/guardian entries) | PASS — consistent with `SPECS` |
| Watcher state/pid | `~/.sovereign/bridge/watch-state.json`, `watcher.log`, PID 28486 ALIVE | PASS — ticking; 246 sidecars historic |

## Git summary (read-only)

- Bridge (`8df753d`): `M×8` + staged `A` (170) + untracked (`.backups/`, `fabric.template.json`, `Blackbox/`, `download_app/`, `research/`, `guardian/`, `audit/`, caches). **No commit by this session.**
- Blackbox (`025cb12`): `M×4` + untracked docs. **No commit by this session.**
- Aimove (`a58da72` sync-in 21:48): `M` ×4 + conflict sidecars at repo root. Watcher sync-in commits are bridge.py's own design (per-run commits) — pre-existing policy, not this session's.

## Conflicts documented (no resolution attempted)

1. `tools/soval.py` live↔bridge divergence (lock vs lock+FUSE-fallback).
2. `Aimove/src/fabric.ts` live↔bridge divergence (env-injection improvement only on bridge).
3. Guardian copies diverge bidirectionally; neither is `SPECS`-authorized.
4. Blackbox bridge snapshot stale in 4 files; root diff uncommitted; bridge Blackbox staged but uncommitted.
5. `.backups/` re-created inside watched tree (Task 2 root cause).
6. Concurrent second actor still editing bridge tree (hashes may drift).

## Standing note (operator instruction)

"If analysis finds no immediate solution, ask the guardian to supply what suits its state —
Blackbox included." Logged as an **escalation rule for Tasks 2–4**: any blocker without a
safe autonomous fix is escalated to guardian-supplied handling (with human approval) rather
than guessed. Not triggered in Task 1 (all findings are enumerable; no repair attempted).

**Task 1 gate: PASS** (inventory complete, conflicts documented, nothing merged/deleted).
Tasks 2–4 **NOT STARTED**, awaiting approval.
