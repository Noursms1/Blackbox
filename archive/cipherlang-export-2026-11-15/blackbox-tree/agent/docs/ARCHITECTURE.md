# ARCHITECTURE — BLACKBOX + AGENT
## 1. BLACKBOX engine
cli.scan(root) → collect() → adapters.collect_facts → IR → graph/score → report (json/md) + modernized/ + agent_events.jsonl
## 2. AGENT (two modes)
### PUBLIC/MONITOR (default)
- Monitor.git/status/diff (read-only)
- analyzer.analyze() (hashes + duplicates)
- registry TaskRegistry + AuditLog (hash-chained, writes ONLY agent/data/)
- No writes to Blackbox/
### OWNER/FACTORY (owner session only)
- agent/workspace/{tools,applications,experiments,builds,manifests,exports}
- factory.create_tool() → writes to workspace only (traversal blocked)
- run_tool() → subprocess cwd=tool/ (isolation, not OS sandbox)
- Export/ZIP only (no auto integration)
## 3. Flows
Upload → Snapshot ORIGINAL → VERIFY sha → WORKING → blackbox scan (worker) → modernized → PACKAGE/VERIFY → SSE events → Storage (Local/Drive/Browser) → Download
Chat → AimoveAdapter POST /tasks → poll GET /tasks → COMPLETED
