# PROJECT_MAP — BLACKBOX Architecture Map
Baseline: 6143350 (verified HEAD)
Structure:
- blackbox/ — engine (cli, ir, graph, metrics, score, transpiler/, adapters/)
- web/ — SaaS backend (app, auth, config, crypto, db, jobs, registry, saas_router, storage/)
- agent/ — Internal supervisor (monitor, analyzer, factory, registry, tests, workspace/)
- tests/ — engine tests (blackbox, phase3, phase4, parser)
- docs/ — architecture memos (older)
Verification: VERIFIED (git status + source scan 2026-11-09)
