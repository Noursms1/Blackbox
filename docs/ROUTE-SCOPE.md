# Which routes start a tool with the scope they authorised

A run authorises a scope. The guard refuses a connection outside it, but only if
the scope reaches the process that sends: `engine.runner.run_tool` installs the
guard only when `scope_hosts` is not `None`.

`blackbox routes <path> --install <install function>` reads the call sites that
start a tool and the routes that reach each one.

```
Call sites that start a tool: 79
Pass the scope: 19
Start without it: 60
Unknown: 0
Routes that reach a start: 3
```

On `curated-arsenal` at `9e833da`, the three routes - `app.api_run_tool`,
`app.api_workflow_recon`, `app.api_smart_scan` - all reach the child through
`app._run_one` at `app.py:1719`, which passes `scope_hosts`. The 60 start sites
that pass no scope are scripts and helpers, and no route reaches any of them;
their route list is empty, which is how the section says the call layer found no
chain rather than that there is none.

## What it does not establish

- The call site passing `scope_hosts` says which argument is passed, not what it
  holds. Whether that value is the authorised scope is a second reading.
- Whether the child's guard then refuses an out-of-scope host is the
  guard-coverage section's answer, not this one. The two together answer the
  question; either alone answers half of it.
- A start site the call layer cannot see is `unknown`, never `unscoped`.
