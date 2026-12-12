# BLACKBOX CHANGELOG

| Version | Tag | Commit | Headline feature | Test count | Notes |
|---------|-----|--------|------------------|------------|-------|
| v0.1.0 | — | — | Legacy scan baseline | — | Initial release |
| v0.2.0 | — | — | Generic heuristic adapter | — | AdapterRegistry baseline |
| v0.3.0 | — | — | Scan + ledger + update_items | — | v0.3 storage/schema |
| v0.4.0 | — | — | SEC-SECRET detection / mapping | — | v0.4 ledger reasons |
| v0.5.0 | v0.5.0 / v0.5.1 | 3847db3 / 71c7555 | External repositories (gitrunner workspace, allowlist, archive zip-slip/bomb, safe path collector, schema v3) | 59 | Hardening fix 71c7555 (core.symlinks=false, process-group timeout kill) |
| v0.6.0 | v0.6.0 | dca61aa | Propose/verify sandbox (no apply) | 72 | Schema v4; sandbox temp copy; redacted patches; fingerprint diff verify |
| v0.7.0 | v0.7.0 | 7a24de8 | SEC-SECRET indirection whitelist + Java adapter (tree-sitter) | 94 | Schema Option A (no v5); SEC-SECRET fix in mapping.py; Java adapter via tree-sitter-java |
| v0.8.0 | v0.8.0 | 671cea7 | `repo apply` (operational, audited, reversible) + `repo propose`/`verify` CLI wiring | 138 | Schema v5 (applied_proposals); apply/rollback service; gitrunner allowlist wrapper; `--verify-timeout` |
| v0.8.2 | (this release) | — | Docs: fix CHANGELOG v0.8.1 row (tag, test count); no code changes | 147 | Docs-only release. No code, schema, or test changes. Tagged at merge commit on master. |
| v0.8.1 | v0.8.1 | 3b6f559b | Patch release: version alignment (0.8.1), propose/verify CLI, applied_id output, doc/CHANGELOG | 147 | Docs-only fixes: version alignment (0.8.1), CLI propose/verify, applied_id output, hooks test hardening; no schema change |

v0.8.2 is the current docs-only patch release. v0.8.0 and v0.8.1 tags must not be modified.
