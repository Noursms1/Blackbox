# CipherLangApp — Integration & Monitoring Guide

**Last updated:** 2026-11-15 · **Engine matrix endpoint:** `GET /api/security/engines` · **Tests:** 269 passed / 1 skipped

This document is written for **external tools and agents** — CI pipelines, IDE
extensions, MCP-driven assistants, and adjacent projects (e.g. `neural-scan`)
— that want to consume, monitor, or extend CipherLangApp. Nothing in this
document requires reading the source code.

---

## 1. Core principle: no language is owned by a single tool

Every language in the system is served through an **engine routing layer**
(`SecurityAuditEngine.scan()`), and every language publishes **all engines
that can serve it** — not just the primary one:

| Language(s) | Primary engine | Fallback / pending engines |
|---|---|---|
| `html`, `javascript` | `neural-scan-ast` (AST + taint) | `legacy-regex` |
| `python`, `php` | `legacy-regex` | `neural-scan-ast` (pending coverage) |
| everything else (`java`, `c`, `cpp`, `csharp`, `go`, `rust`, `ruby`, `kotlin`, `swift`, `sql`, `bash`, `css`, `json`, `yaml`, `xml`, `markdown`, `generic`, …) | `generic-reviews` (review-level) | any engine may claim them next |

The **live matrix** (with versions) is machine-readable:

```bash
curl -H "Authorization: Bearer $TOK" http://127.0.0.1:8090/api/security/engines
```

```json
{
  "languages": {
    "html":       [{"id": "neural-scan-ast", "version": "1.0.0", "mode": "ast+taint"},
                   {"id": "legacy-regex",    "version": "1.0.0", "mode": "line-regex"}],
    "python":     [{"id": "legacy-regex",    "version": "1.0.0", "mode": "line-regex"},
                   {"id": "neural-scan-ast", "version": "1.0.0", "mode": "ast+taint"}]
  },
  "routing": { "html": "neural-scan-ast (primary); legacy-regex kept as fallback engine", ... },
  "sarif": "POST /api/security/sarif converts any scan to SARIF 2.1.0 ..."
}
```

**Extending:** a new engine (or an upgraded `neural-scan` covering Python) is
added by extending the routing in `scan()` — the endpoint contract below
never changes, so consumers do not break.

---

## 2. Endpoints (all auth-protected)

All endpoints require `Authorization: Bearer <token>` from
`POST /api/auth/login` (HTTP 401 otherwise).

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/auth/login` | POST | `{username, password}` → `{token}` |
| `/api/security/scan` | POST | Unified scan; routes by language to the best engine |
| `/api/security/scan-ast` | POST | Force the AST engine (neural-scan) |
| `/api/security/sarif` | POST | Same routing, **SARIF 2.1.0 output** |
| `/api/security/engines` | GET | Live engine matrix + versions + routing |
| `/api/download` | GET/POST | Requires auth (since 2026-11-14 hardening) |

### 2.1 Scan contract (machine-readable)

```bash
TOK=$(curl -s -X POST http://127.0.0.1:8090/api/auth/login \
      -H 'Content-Type: application/json' \
      -d '{"username":"...","password":"..."}' | jq -r .token)

curl -s -X POST http://127.0.0.1:8090/api/security/scan \
  -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' \
  -d '{"code":"<button onclick=\"go()\">c</button>","language":"html"}'
```

Response (abridged):

```json
{
  "status": "success",
  "language": "html",
  "engine": "neural-scan-ast",
  "engine_version": "1.0.0",
  "duration_ms": 312.4,
  "summary": {"total": 1, "by_severity": {...}, "by_confidence": {"confirmed": 1, ...}},
  "findings": [{
    "title": "Inline Event Handler (AST)",
    "severity": "high",
    "confidence": "confirmed",
    "cwe_id": "CWE-79",
    "line_number": 1,
    "code_snippet": "...",
    "remediation": "...",
    "explanation": "...",
    "safe_example": "..."
  }]
}
```

Key fields for automated consumers:

- **`engine` / `engine_version`** — which tool produced the findings. If a
  language later switches engines, consumers can detect it from these fields.
- **`duration_ms`** — wall-clock scan cost, for performance monitoring/SLA.
- **`confidence`** — `confirmed` (AST- + taint-grounded), `potential`
  (AST pattern, untracked data flow), `review` (heuristic). Severity gates
  should key on `confirmed`.

---

## 3. Feeding adjacent tools (SARIF 2.1.0)

`POST /api/security/sarif` returns a standards-compliant SARIF log:

```bash
curl -s -X POST http://127.0.0.1:8090/api/security/sarif \
  -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' \
  -d '{"code":"var q=location.search;document.getElementById(\"o\").innerHTML=q;","language":"javascript"}' \
  > findings.sarif
```

Schema conformance:

- `version: "2.1.0"`, `$schema: ...sarif-2.1.0.json`
- `runs[0].tool.driver.rules` — one rule entry per finding type (`shortDescription`,
  `defaultConfiguration.level`, CWE in `properties`)
- `runs[0].results[]` — `ruleId`, `level` (critical/high→`error`,
  medium→`warning`, low/info→`note`), `locations` with
  `uri` / `startLine` / `startColumn` / `snippet`, and app-specific data in
  `properties` (`confidence`, `remediation`, `originalTitle`), plus
  `fingerprints` for stable deduplication across runs.

Downstream mappings already supported by this shape: GitHub Code Scanning,
Azure DevOps SARIF viewer, VS Code SARIF extension, `sarif-tools`/`sarif-fmt`
CI utilities, and any custom tool that reads SARIF.

**Adjacent projects:** `neural-scan` itself also emits SARIF natively
(`neural_scan.cli scan <path> --format sarif`), so findings can be merged
with any SARIF consumer without format conversion.

---

## 4. Performance monitoring

Three built-in observability channels:

1. **Per-request latency** — `duration_ms` in every scan response. A
   monitoring agent can log/alert on p95 per language. Typical values:
   HTML/JS AST scans run in a subprocess (venv-isolated); budget ≥ 300 ms
   per request, legacy regex paths ≪ 100 ms.
2. **Access logs** — uvicorn logs every request (`POST /api/security/scan HTTP/1.1" 200 OK`)
   to stdout; scrape with any log collector.
3. **Session context** — when `session_id` is supplied, scans are persisted
   to the session (`last_security_scan`), giving a queryable audit trail
   (`GET /api/session/{id}/messages` shows history).

Recommended monitor loop for an MCP/agent tool:

```
every N minutes:
  tok = login()
  probe = minimal vulnerable HTML/JS fixture
  res  = scan(probe, language=html)
  assert res.summary.total >= 1 and res.engine == "neural-scan-ast"
  track res.duration_ms   # alert if p95 exceeds budget or fixture misses
```

The probe doubles as a **canary**: if routing or the AST bridge breaks, the
assertion fires before real users are affected.

---

## 5. Report-writing integration

Findings arrive as structured JSON, so report generation is mechanical:

| Consumer | How |
|---|---|
| Markdown/HTML report | Render `findings[]` grouped by `severity`, filter `confidence == confirmed` |
| CI gate | Fail build if any `confirmed` finding with severity ≥ `high` |
| Ticket import | One ticket per finding: `title` + `cwe_id` + `code_snippet` + `remediation` |
| Baseline diff | Persist `finding_id`/`fingerprints` from SARIF, diff across runs |

Suggested gate command:

```bash
curl -s -X POST .../api/security/sarif -d @payload.json | \
  jq -e '[.runs[0].results[] | select(.properties.confidence=="confirmed")] | length == 0'
```

---

## 6. Rust support (v3.0, owner-authorized 2026-11-15)

Rust is a **deep** language: tree-sitter AST + taint-lite, same posture as
HTML/JS. Regression anchors: `legacy_main.rs` (20 real vulns → 21 findings,
0 FP on 8 traps), `clean_main.rs`/`fp_traps.rs` (0 findings).

### 6.1 Rules (neural-scan 1.1.0)

| rule_id | CWE | severity | confidence |
|---|---|---|---|
| rust-hardcoded-secret | 798 | critical | confirmed |
| rust-command-injection | 78 | critical | confirmed |
| rust-sqli-format | 89 | critical | confirmed (taint) / potential |
| rust-unwrap-external | 248 | high | confirmed |
| rust-path-traversal | 22 | high | confirmed (taint) / potential |
| rust-ssrf | 918 | high | confirmed (taint) / potential |
| rust-unsafe-transmute | 787 | high | confirmed (no `// SAFETY:`) |
| rust-chmod-777 | 732 | high | confirmed |
| rust-unsafe-nosafety | 787 | medium | potential |
| rust-md5 | 327 | medium | confirmed |
| rust-insecure-random | 338 | medium | potential |
| rust-log-injection | 117 | medium | potential |
| rust-toctou | 367 | medium | potential |
| rust-temp-predictable | 377 | medium | confirmed |
| rust-int-overflow | 190 | low | review |

Trap exclusions (produce **zero** findings): numeric consts in secret-named
symbols, public URLs, `// SAFETY:`-annotated unsafe blocks,
`unwrap_or`/`unwrap_or_else`, code inside comments, sanitizer helpers,
literal-URL fetches.

### 6.2 Modernizer contract (`POST /api/modernize`, language=rust)

```json
{
  "language": "rust", "language_supported": true, "analysis_depth": "deep",
  "method": "ast_rewrite+suggestions",
  "tool_used": "custom-ast-rewriter (python, no cargo)",
  "summary": {"changed": true, "applied": 4, "suggested": 16, "total_changes": 20},
  "diff": "--- a/legacy_main.rs\n+++ b/legacy_main.rs\n...",
  "changes": [{"line": 64, "cwe": "CWE-248", "before": "...", "after": "...", "reason": "..."}],
  "unsupported_reason": null,
  "next_steps": ["Run the Windows export bundle for the native tier: ..."]
}
```

Golden rule: `changed:false` is **never** silent — `method`, notes and
`next_steps` always explain why. Applied rewrites are semantics-preserving
and AST-verified (`unwrap` → `expect`); everything else is documented as
suggestions rather than silently skipped.

The native tier (`cargo clippy --fix` / `cargo fix --edition` / `rustfmt`)
lives in `windows_export/` — the phone has no Rust toolchain (~1 GB).

---

## 7. Language support matrix (v3.0)

`GET /api/security/engines` now returns per-language metadata:

```json
"languages": {
  "rust": {"depth": "deep", "supported": true,
           "engines": [{"id": "neural-scan-ast", "version": "1.1.0", "mode": "ast+taint"},
                       {"id": "legacy-regex", "version": "1.0.0"}],
           "rules_count": 14, "last_tested_at": "2026-11-15"},
  "python": {"depth": "normal", "supported": true, ...},
  "powershell": {"depth": "unsupported", "supported": false, "engines": [], ...}
}
```

| depth | meaning | languages |
|---|---|---|
| deep | AST + taint, full rule set | html, javascript, css, rust |
| normal | real engine, no taint yet | python, php, bash, sql, json, yaml |
| shallow | review-level checks only | java, c/c++, csharp, go, ruby, kotlin, swift, xml, markdown, generic |
| unsupported | honest refusal — never silent zeros | objective-c, powershell, any unknown explicit id |

Unknown explicit language ids keep their own id (never collapsed to
`generic`) and every scan response carries `language_supported`,
`analysis_depth`, `unsupported_reason`, `next_steps`.

---

## 8. Hardening limits (env-tunable)

| Var | Default | Meaning |
|---|---|---|
| `CIPHERLANG_SCAN_RATE_MAX` | 60 | max scans/min per client (429 beyond) |
| `CIPHERLANG_MAX_CODE_BYTES` | 1048576 | 1 MB scan payload cap (413 beyond) |
| login limiter | 5/min | per-username login attempts (401 beyond) |

Note for test suites: `tests/conftest.py` relaxes both limits in-process;
the 429/413/401 behaviors are covered explicitly in `test_scan_limits.py`.

## 9. Windows export bundle

`windows_export/` + `export_to_zip.py` (run in the project root) produce
`CipherLangApp_Windows.zip` for a real machine; see
`windows_export/README_WINDOWS.md`. On the phone the ZIP lands at
`/storage/emulated/0/belgi_data/Connect/`.

---

## 10. Changelog (integration-relevant)

| Date | Change |
|---|---|
| 2026-11-15 | **Rust deep engine** (tree-sitter + taint, 15 rules, 20/20 vulns + 0 FP on 8 traps); Rust modernizer (`ast_rewrite+suggestions`, 20 documented changes on the acceptance fixture) |
| 2026-11-15 | Honest language classification: `language_supported`/`analysis_depth`/`unsupported_reason`/`next_steps` on all scan + modernize responses; unknown ids never collapse to `generic` |
| 2026-11-15 | Engine matrix v2: per-language `depth`/`supported`/`rules_count`/`last_tested_at`; `neural-scan-ast` → 1.1.0 |
| 2026-11-15 | Windows export bundle (`windows_export/`, `export_to_zip.py` → `CipherLangApp_Windows.zip`) |
| 2026-11-15 | AST routing for HTML/JS in `/api/security/scan` (legacy FPs removed: `content=`, `phone=`, `position=`, comments, `application/json`; gaps closed: `style=`, `innerHTML`, `javascript:`) |
| 2026-11-15 | `GET /api/security/engines` engine matrix; `engine`/`engine_version`/`duration_ms` in all scan responses |
| 2026-11-15 | `POST /api/security/sarif` SARIF 2.1.0 export for adjacent tools |
| 2026-11-14 | `/api/download` requires auth; `/api/security/scan-ast` introduced |
