# BLACKBOX AI Agent — Architecture (2026-11-07)

```text
blackbox/
├── agent/
│   ├── orchestrator.py       # receives IR + AST + errors + provenance
│   ├── grammar_agent.py      # detects missing/incompatible grammars
│   ├── analysis_agent.py     # relations/functions/dependencies summary
│   ├── security_agent.py     # risk + path findings (reads only)
│   ├── repair_advisor.py     # next repair commands + tests (no auto-apply)
│   └── evidence_validator.py # blocks FALLBACK→OK promotion / hallucinated evidence
├── adapters/                 # untouched parser pipeline (AST + fallback)
├── ir.py                     # frozen IR 1.0.0-phase3
├── cli.py                    # scan entry (provenance-rich JSON/Markdown)
└── graph.py                  # legacy name-match (unchanged)
```

Flow: adapters → IR → agent → BLACKBOX Report (findings + errors + recommendations + confidence + repair plan).

## Guardrails (non-negotiable)
- Provenance never promoted (TIER_B never reported as TIER_A).
- No external code upload without explicit consent.
- Repair suggestions require regression + human approval.
- Local-first: zero new runtime deps for the MVP (orchestrator + validator are rule-based, not LLM).
- Graph engine deferred (Paper-03 roadmap).
