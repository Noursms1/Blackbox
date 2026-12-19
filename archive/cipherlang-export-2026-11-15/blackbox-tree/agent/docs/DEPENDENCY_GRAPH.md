# DEPENDENCY_GRAPH

BLACKBOX (engine) → (subprocess) blackbox scan --modernize
  → adapters/registry, transpiler/*, ir, graph, metrics, score
  → out/modernized/, modernize-index.json (orig/new sha + py_compile)

AGENT (supervisor)
  → monitor (git status/diff, HEAD)
  → analyzer (hashes, duplicates)
  → registry (tasks.jsonl, audit.jsonl hash-chained) — weights only in agent/data/
  → factory (workspace/tools, manifests/, exports/)
    → py files, pyproject-like deps (isolated per tool)
    → subprocess cwd=tool (no blackbox import)

Web (SaaS)
  → app.py (jobs, SSE, upload, chat)
  → saas_router (auth/orgs/projects/storage/system/agents)
  → auth (sessions, memberships, roles, CSRF)
  → jobs (SQLite jobs/events/changes/snapshots)
  → storage (Local/Drive/Browser)
  → registry (engine health)
