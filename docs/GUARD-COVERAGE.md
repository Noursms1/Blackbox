# Guard coverage: which paths a guard reaches, and which are outside it

A guard that refuses a connection is only useful where it is installed, and an
install is not always a call. `blackbox guard <path> [--install <dotted name>]`
and the report's `guard_coverage` section answer, for a named install function:
who calls it, what carries it to a process that sends, and which paths are not
covered.

## The two install shapes

1. **A call.** `from engine import net_guard` then `net_guard.install()` is an
   edge now: the call layer resolves a call through an imported module of the
   tree, the same rule the import layer applies one level up. Before that rule
   the call was refused as `attribute_call` and every install in the tree was
   invisible.
2. **A bootstrap.** A string constant holding `import <module>` and
   `<module>.install()`, written to a `sitecustomize` or startup path that the
   child's interpreter imports before it builds its first request. No call
   expression in the tree contains this, so a check built on call edges alone
   reports the guard missing while it is demonstrably installed.

## The verdicts

- **covered** when an entry point reaches a direct caller, or when a bootstrap
  that installs the guard is written into the startup path of a child the tree
  starts, or when the process that starts the child comes from the module that
  writes the bootstrap.
- **not covered** when a process boundary is reached from an entry point and
  nothing in that module writes a bootstrap that installs the guard.
- **unknown** when no entry point in the tree reaches the boundary, so whether it
  runs inside a guarded child is not established here. Unknown is never reported
  as not covered: a guard that is installed and reported missing is the failure
  this section exists to prevent.

## The measured case

On `Noursms1/curated-arsenal` at `f43ec32`, `blackbox guard . --install
engine.net_guard.install` reports one direct caller
(`scripts/inventory_scan.py:91`), four bootstrap installs
(`engine/program_headers.py:46`, written into the child by
`engine.runner.prepare_header_bootstrap` at `engine/runner.py:338` and `:361`),
and the child itself at `engine/runner.py:618`, reached from
`app.api_run_tool` and `app.api_workflow_recon` through `app._run_one` ->
`engine.runner.run_tool` -> `engine.runner.prepare_header_bootstrap`. Of 102
process boundaries, 4 rows are covered, 0 are not covered, and 101 are unknown
under the rule above.

## What it cannot see

- A guard installed by a shell wrapper, a container entrypoint or a build step
  outside the tree.
- A process started by a mechanism this tree does not call.
- Whether the child's environment actually carries the bootstrap path at run
  time: that is read from the module that writes the bootstrap, not from the
  process.
