# BLACKBOX

BLACKBOX is a local-first legacy system intelligence and modernization engineering platform.

## Status: not complete

BLACKBOX is not a finished product and this README does not claim it is. Every
report it produces carries a criterion-status block that marks each of the six
criteria met, partial or not met, with the measured reason.

At engine v0.8.6 the likelihood criterion is **partial**: a path in the structure
is not evidence that the path is taken, and the analysis collects no trace and no
log, so a theoretical path never becomes an execution probability without
evidence. The version named here is the engine this file ships with, read from
`blackbox/__init__.py`; the criterion text is the one the report prints, and
`tests/test_v129_capability_baseline.py` fails when the two drift.
Business impact, priority and the justification for it are partial wherever a
finding sits outside every risk: those rows say UNKNOWN and give the reason.

## Current capabilities

- Safe, read-only project discovery
- Legacy technology detection
- File inventory, with every file's outcome stated rather than implied
- Dependency extraction, and a separate import graph layer
- A call layer for Python, Ruby, Go, Java and PHP, with every unresolved call
  counted by its reason
- Symbol extraction, including parser-backed symbols for the parsed languages
- Business-rule candidate extraction
- Compatibility signal detection
- Evidence-backed risk assessment, with an evidence index
- Capability gaps: what the engine could not read, and why
- A baseline and a delta between two runs, refusing a comparison that would not
  mean anything
- Technology-specific modernization planning
- JSON, CSV, HTML and SARIF output, and a schema-checked export

### With an execution trace

If you have a run log, an access log or a profiler trace, convert it to the
`blackbox-trace v1` format and pass it in:

    python -m blackbox "C:\Projects\LegacyERP" --out "C:\blackbox-output" --trace run.trace

A finding the trace records is then reported as `execution, observed in the
trace`; everything the trace does not mention keeps the claim its static evidence
supports. Without a trace nothing changes. The format and the refusal rules are
in `docs/PROBABILITY_MODEL.md`.

## What is proven, and what is not

`docs/CAPABILITY-BASELINE.md` records what BLACKBOX proves today, capability by
capability, with the limit of each one beside it. It is the baseline any later
claim is measured against, and `tests/test_v129_capability_baseline.py` fails
when a claim in it drifts beyond what is proven.

## Progress

Each line is a step that landed, the commit that carries it, what it made
certain, and what it still leaves open. A line is not a claim that the step is
finished.

- 2026-12-25 - Licence. `e6b2e26`. The repository declares `LicenseRef-Proprietary`
  in `pyproject.toml` and now carries the notice at the root that the declaration
  points at, exactly as the owner approved it: evaluation-only permitted use,
  reports from a client's code owned by the client while the software, rules,
  schemas, templates and method stay with the owner, government conditions in the
  agreement with no claim of sovereignty or certification, and Egypt with Cairo's
  courts as the governing law. Leaves open: the complete third-party notice the
  text refers to is a separate document and is still outstanding, so the file says
  the list is declared rather than complete.
- 2026-12-25 - C# call layer. `a8150b6`. The call layer reads C# through the
  `tree-sitter-c-sharp` parse tree and answers five call shapes, counting every
  call it cannot answer by its own reason. Measured on JamesNK/Newtonsoft.Json at
  `52fa3ae`: 12,959 of 47,904 call sites resolved (27.05%); on App-vNext/Polly at
  `2f2627d`: 4,750 of 34,562 (13.74%). Leaves open: ownership, a running-program
  call graph, BCL resolution, overload sets (940 and 1,180 collapsed), the fact
  that a parse is not a compile, and anything about behaviour. The share is a
  property of those two trees, not of C#.

### The C# series, commit by commit

The series that made C# measurable, and what each commit in it establishes. The
line above names the layer; these name the steps that put it there.

- `a8ff090` - the fixture, red before the layer exists. Six tests that cannot
  pass until the layer is written, so the layer's arrival is a change of state
  rather than a claim.
- `a8150b6` - the layer. Five call shapes answered, every other call counted by
  its own reason, and the grammar declared beside the module that imports it.
  Proves the shape of the answer on two real trees. Leaves open ownership, the
  running-program graph, BCL resolution, overload sets, and that a parse is not a
  compile.
- `5deaf2c` - the changelog entry naming `a8150b6`, because the repository's rule
  is that a product commit is named in the changelog and the check reads the sha
  the branch actually carries.
- `5af8e22` - the exit proof, naming the series, the refusals by reason on both
  trees, and the limits in its own words.
- `f9e3f69` - the merge with the licence, which landed first; the two Progress
  lines sit beside each other rather than one replacing the other.

### The gate 1 series, commit by commit

- `710f624` - the input contract: `blackbox/input_manifest.py`, manifest identity,
  per-file dispositions and the final state of every path, with its 41 tests. What
  it proves: the manifest says what was read, what was not, and why, per path.
  Leaves open: the rollup that presents it, which is the next commit.
- `0f13424` - the six-state rollup map, a projection over the manifest that stores
  nothing. Proves the mapping is declared rather than implied; leaves open the
  code and the fixture that would hold it.
- `3c03000` - the rollup fixture, red before the implementation: nine tests that
  fail with `ModuleNotFoundError: No module named 'blackbox.gate1_rollup'`. The red
  run is recorded as evidence, not carried in the tree.
- `3d53c10` - the rollup itself, turning those nine red into nine passed. Proves
  the six states sum to the subject denominator, that no path sits in two states,
  and that an unmapped reason fails the rollup instead of dropping the row.
- `d6e8988` - the claims view over the capability register, with status derived
  from evidence rather than typed.

## Safety

BLACKBOX does not execute imported source code, scripts or binaries.

The current version does not modify source files.

## Installation

Windows PowerShell:

    py -3.11 -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e ".[dev]"

## Run

    blackbox "C:\Projects\LegacyERP" --out "C:\blackbox-output"

Alternative:

    python -m blackbox "C:\Projects\LegacyERP" --out "C:\blackbox-output"

## Test

    pytest

## Generated files

Written by `blackbox <path> --out <dir>` on a fixture, listed in the order the
run writes them:

- report.json
- report.html
- dependency_graph.json
- dependency_graph.mmd
- call_graph.json
- evidence_index.json
- capability_gaps.json
- capability_gaps.md
- files.csv
- dependencies.csv
- risks.csv

## Support maturity

A detected file is not proof of language support, so the report states what each
language gets, not whether it is "supported":

- **Read by a parser:** Python (`ast`), JavaScript and TypeScript, Ruby, Go, Java
  and PHP (tree-sitter grammars, declared in `pyproject.toml`). The report names
  the grammar that read each file, so a zero for a language is a statement about
  a parse tree and not about a regular expression.
- **Read by a rule pack:** the labels the detector writes, with regex rules and
  framework knowledge. This is pattern matching over text and the report says so.
- **Counted and not analysed:** a label with no analyser is counted and named
  apart, never folded into the analysed total.

The call layer is narrower than the parser layer: it builds edges for Python,
Ruby, Go, Java and PHP only, with its own resolution rule per language and every
refused call counted by reason. `docs/CAPABILITY-BASELINE.md` carries the current
numbers per language and `docs/LANGUAGE_COVERAGE.md` carries the plan and what
each phase deliberately leaves out. Behavioral equivalence testing does not exist
yet and nothing in this repository claims it.

## Progress log

Each line records a step as it landed: the date, the commit that carries it, what it
proves, and what it leaves open. A line does not say a step is finished.

- 2026-12-25 — input contract: `blackbox/input_manifest.py` and `tests/test_input_contract_matrix.py`. commit: <sha-of-this-commit>. proves: 41 tests green at engine 0.8.6 on fixture trees — the subject boundary is named and is not config; the two subject hashes and the scope hash are separate; the four final states are a view over dispositions and sum to the subject denominator; the denominators are layers, so an ingestion refusal never sits inside the analysed ratio; every refusal is named; the manifest is isolated from ambient git config, and a repository-level core.excludesFile is recorded when it acts. leaves open: classification by marker and by .gitattributes (named as gaps in the row); no analysis layer exists, so the manifest reports eligibility and never "analysed"; nothing is wired into the CLI yet.

- 2026-12-25 — gate 1 rollup map: `docs/GATE1-ROLLUP.md`. commit: <sha-of-this-commit>. proves: the six-state inventory equation is a mapping from the manifest's four final states, one source per state, with the arithmetic shown on a five-file tree and the five invariants the view must hold. leaves open: the rollup is not implemented; the two classifications are decided here and reversible by one word each.

- 2026-12-25 — gate 1 rollup fixture: `tests/test_gate1_rollup.py`. commit: <sha-of-this-commit>. proves: nine tests hold the rollup invariants before the code exists, and the recorded red run is a collection error on the absent module — sum to the subject denominator once a run completes, exclusivity, a reason for every non-Analysed file, an unmapped reason raising rather than dropping a row, pending visible before the analysis run, symlinks outside the six. leaves open: the rollup is not implemented in this commit; two of the nine were corrected while implementing it, and the corrections are named in the implementation's line.

- 2026-12-25 — gate 1 rollup: `blackbox/gate1_rollup.py`. commit: <sha-of-this-commit>. proves: the nine-test fixture goes from a collection error to 9 passed, and three deliberate breaks are each caught (binary mapped to Unsupported, eligible called Analysed without a run, an unmapped reason silently excluded). leaves open: the rollup is a projection with no renderer and no report wiring; the analysis-run vocabulary is only the single value "analysed"; and the fixture needed two corrections while implementing, both recorded in the report.

- 2026-12-25 — claims view: `docs/CLAIMS-VIEW.md`. commit: <sha-of-this-commit>. proves: a claim is a register row plus evidence, with four added columns (claim id, status, evidence, last verified) and status derived from evidence rather than typed, across six statuses. leaves open: the view is specified, not generated; claim ids beyond CL-014 are unassigned; INTERNAL_ONLY is to be filtered out of external documents, which no renderer implements yet.
