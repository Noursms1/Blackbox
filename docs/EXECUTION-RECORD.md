# Execution record v2

A run is evidence only if the record says what the runtime actually did. This
document is the contract `blackbox/exec/record.py` enforces and
`blackbox/exec/runner.py` produces.

## What the record carries

Every field below is present in every record. Where the runtime cannot report a
value, the field says `not_applied`, `not_measured` or `not_available` - never
the requested value standing in for the applied one, and never an absent key.

| Group | Fields |
| --- | --- |
| Identity | `schema`, `attempt_id`, `run_id`, `purpose` |
| Tree | `base_sha`, `tree_sha_before`, `tree_sha_after` |
| Image | `image_ref`, `image_digest` |
| Invocation | `argv`, `cwd`, `container_user`, `mounts`, `network_mode`, `env_allowlist` (names only) |
| Caps | `limits_requested`, `limits_applied`, `limits_mismatch`, `inspect_limits_verified` (true only when the applied caps were read back from `docker inspect`, so it covers the limits the runtime reports and not the wall cap the runner enforces), `inspect_limits_verified_from` |
| Time | `started_at`, `finished_at`, `duration_seconds` |
| Outcome | `exit_code`, `exit_code_source`, `signal`, `oom_killed`, `status`, `interrupted`, `reason` |
| Output | `stdout_sha256`, `stderr_sha256`, `stdout_bytes`, `stderr_bytes`, `output_limit_bytes`, `output_truncated`, `stdout_tail`, `stderr_tail` |
| Evidence | `artifacts` |
| Measurement | `peak_rss_mb`, `peak_rss_source`, `cpu_seconds`, `cpu_seconds_source` |

## What makes a record valid

- A missing field is a refusal to write, not a hole: `RecordIncomplete`.
- `env_allowlist` holds bare names. A name containing `=` or whitespace is a
  value in disguise and the record is rejected.
- `status: ok` requires `exit_code == 0`, an empty `limits_mismatch`, and
  `inspect_limits_verified` true. A run that was not read back from the runtime cannot
  be a success.
- `limits_applied` comes from the runtime (`docker inspect`), not from the flags
  the runner passed. `limits_mismatch` lists every cap where the two differ, and
  any difference makes the status `policy_mismatch`.
- The record is written as `running` **before** the container starts, so a host
  that dies mid-run leaves a record that the next process closes as
  `interrupted` with the reason. `reconcile()` is idempotent.

## Statuses

`queued`, `running`, `ok`, `failed`, `killed_wall`, `killed_oom`,
`policy_mismatch`, `unverified`, `interrupted`, `not_started`.

`unverified` is the one worth keeping in mind: the run may well have done what
was asked, but the runtime did not report the applied configuration, so nothing
in the record supports calling it a success.

## What this record does not prove

- Peak RSS: the runtime does not report it for a removed container, and v1 does
  not sample. The field says so; a memory claim needs `killed_oom` from the
  runtime or a sampler added later.
- CPU time: same reason, same field.
- Disk: no runtime-level disk cap is applied in v1; the field is `not_applied`,
  and that is a gap, not a policy.
