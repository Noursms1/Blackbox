# INTEGRATION_STATUS (2026-11-09)

| Integration | Status | Evidence |
|---|---|---|
| BLACKBOX Snake→ web/app | VERIFIED | run_modernize_job + SSE |
| AGENT Monitor→ BLACKBOX | VERIFIED | ProjectMonitor git status/diff |
| AGENT Factory→ workspace | VERIFIED | create/run isolation PASS |
| BLACKBOX→ AIMOVE | VERIFIED | 8 agents idle, chat queued |
| BLACKBOX→ SOVEREIGN | VERIFIED | filesystem knowledge/repos_cache.json |
| BLACKBOX→ NEXUS | OFFLINE | /health refused (honest) |
| Bridge (BLACKBOX mirror) | VERIFIED (SPECS only) | a3372d3 log, hashes match |
| GitHub sync | NOT_IMPLEMENTED | gh absent, remote empty (UNVERIFIED) |
| Phone/Visitor OTP | DESIGN_ONLY | no code |
| Owner direct edit | PARTIAL | editor works but snapshot write requires authorized save path |

## Duplication / Opportunities
- `report_md.py` vs `report.py` duplicate logic (de-duplicate later).
- `analyzer` tree walk duplicates `jobs.list_files_recursive` (share helper).
- Pipeline `snapshot→verify→working` duplicates `Sovereign Bridge` sha checks (could share).

## Risks
- R-REVOCATION-DURING-RUN: job continues if revoked mid-scan (checkpoint at start only).
- R-PAGINATION-MEMORY: jm.list + Python filter loads rows in memory.
- R-BRIDGE-IMPLICIT: SPECS manual mirror risks drift (hash-checked now).

Gate 5: CLOSED.
