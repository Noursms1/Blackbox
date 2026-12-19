# TEST INTEGRITY (Phase 4.4.1)

| Claim | Verification |
|-------|--------------|
| All tests execute real operations | OFF-Termux dry run: writes only `device_environment.json` as **NOT PERFORMED** (verified `exit=0`, no bench numbers). No hardcoded PASS strings exist in tool source or outputs (`grep PASS` over raw: nothing). |
| NOT PERFORMED → PASS drift | **Not present.** Off-Termux stays NOT PERFORMED after 3 runs (byte-identical except nothing). |
| Failures hidden | **Not present.** Exceptions propagate with traceback; malformed/symlink cases remain in `device_security.json` as `false/retained` flags, not retried-and-passed. |
| Measurements independent of priors | Off-Termux run writes *no* numbers beyond env identity; ON-Termux bench/projection loop *does* invoke `collect_facts`/`scan` per size (real operations, no seed numbers). |
| Every result has evidence/failure reason | **Gap.** `device_benchmark.json`/`device_quality.json`/`device_security.json` currently contain only a placeholder dict (`status: NOT PERFORMED`, empty arrays) — they lack `environment fingerprint`, `timestamps`, `durations`, and per-test `evidence`/`failure reason` fields. Spec Schema (§4) is not satisfied. |
| Spoofing | **FAIL.** Env-var-only `is_termux()` lets any caller produce "device" results (demonstrated §1). Needs corroboration (filesystem + kernel) + stricter write gating. |
