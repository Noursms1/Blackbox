# agent/ — Internal Supervisor + Owner Factory (read-only toward BLACKBOX)

## Two Modes
|c Mode | Read | Write | Execute |
|---|---|---|---|
| PUBLIC/MONITOR (default) | BLACKBOX read-only | `agent/data/` only | no source execution |
| OWNER/FACTORY (owner session only) | BLACKBOX read-only | `agent/workspace/` only | tools inside `workspace/tools/*/main.py` |

## Structure
```
agent/
  __init__.py  monitor.py  registry.py  analyzer.py  factory.py
  tests/test_agent.py  test_factory.py
  data/            # registry + audit (git-ignored)
  workspace/       # OWNER factory only
    tools/  applications/  experiments/  builds/  tests/  manifests/  exports/
```

## Capabilities
- Premortem (L1, doc-only): `docs/PREMORTEM_CAPABILITY.md` + `docs/PREMORTEM_REPORT_TEMPLATE.md`
- LLM Council (L1, doc-only): `docs/LLM_COUNCIL_CAPABILITY.md` + `docs/LLM_COUNCIL_REPORT_TEMPLATE.md`
Registration = documentation only; registration ≠ permission (see each capability's banner).

## Isolation Proof
- `_safe_workspace()` uses `Path.resolve()` + `relative_to` — traversal rejected.
- `_is_protected()` blocks any write outside `agent/workspace/`.
- Tools run `subprocess cwd=tool/` (directory isolation, **not** OS sandbox — documented limit).
- Manifests: `{name, files: {rel: sha256}, deps, created_at}` under `manifests/`.

## Export/Integration
Owner-approved ZIP only; automatic integration into `Blackbox/` **denied** (requires separate authorization + review).
