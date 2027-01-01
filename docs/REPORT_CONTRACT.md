# What the report promises about itself

This document is the counterpart of the claims the report makes on its own
page. If the page and this file disagree, the file is wrong and the page is
what shipped.

## Every summary counter is a length, not an estimate

Each count in the report summary is the length of the collection the body
prints, computed after the report is assembled, so the two cannot drift apart.
Nine of them appear in the strip at the top of the page; the file counts appear
in the coverage block beside it.

| Summary field | Collection it counts | Where the page prints it |
| --- | --- | --- |
| `total_files` | `files` | the file tables and the coverage block |
| `legacy_files` | `files` where `legacy` is true | the coverage block |
| `binary_files` | `files` where `binary` is true | the file table and `report.json` |
| `unknown_files` | `files` whose language is `Unknown` | the "what it could not read" block |
| `dependencies` | `dependencies` | the dependency table |
| `symbols` | `symbols` | the symbol count per language |
| `compatibility_findings` | `compatibility` | the compatibility table |
| `risks` | `risks` | the risk register |
| `graph_edges` | `dependency_graph.edges` | the dependency graph |
| `graph_imports` | `dependency_graph.stats.import_count` | the dependency graph, beside `graph_edges`: an ambiguous import is one statement and one edge per candidate |
| `graph_edges_ambiguous` | `dependency_graph.stats.ambiguous_edges` | the dependency graph: the edges that name more than one candidate |
| `evidence_items` | `evidence_index.items` | the evidence index |
| `priority_items` | `priorities.items` | the priority list, one row per ranked finding |
| `top_priority_file` | `priorities.files[0].file` | the priority list heading |
| `call_nodes` | `call_graph.nodes` | `report.json` and `call_graph.json`; the page does not draw the call layer yet |
| `call_edges` | `call_graph.edges` | same |
| `unresolved_calls` | `call_graph.unresolved.count` | same |
| `truncated_files` | `truncated_files` | the "what it could not read" block, beside the unreadable files |

`report.json` also carries `summary_check`, which repeats each counter next to
the name of the collection it was taken from, so a reader can check the
arithmetic without reading the code.

## When a file was read only in part

A file larger than the input budget (10 MB) is read up to the budget rather than
refused. The cut falls on a line boundary inside the budget, so no analyser ever
sees half a statement. `truncated_files` names each such file with `bytes_read`,
`bytes_total` and `budget`, the coverage block counts them under `truncated`, and
every finding that names one of those files carries `input_truncated: true` in
the report and in the export.

The rule behind the flag: a finding may not imply that its file was read whole.
A finding without the flag comes from a file read in full; a finding with it
comes from a file whose input stopped at the budget, and what was in the rest of
the file was not read. `tests/test_v130_input_budget.py` holds both directions:
the flag is present when the read was partial, and absent when it was not.

One path deliberately does not truncate: `blackbox scan` extracts dependencies
for its store and refuses a file over the budget instead, because it records no
finding that could carry the flag, and a partial dependency list stored without
a mark would under-report silently.

## Values that come from outside the program

A program that reads its configuration from the environment, from the registry
through `GetSetting`, or from an ini, udl or dsn file, carries part of its
behaviour outside its source. The report says so, with the line, and it says
which name it asked for. When the name is computed rather than written, the
finding says that instead of naming a variable it does not know.

The reference half follows the rule this repository keeps relearning: a
connection string that names a configuration file is a finding only when that
file is in the tree, because the file is the evidence. A reference to a file the
tree does not contain is recorded in `references_not_checked` with the reason it
was not read, and it is not reported as though it had been. A VB6 `Environ` read
stays with the compatibility rule that already reports it, so one line never
becomes two findings.

## What each file is doing

`responsibility_map` carries one entry per analysed file: the roles its own text
shows, each with the line, the signal and the basis, and a `primary` role, or
`unknown` when nothing matched. The roles are `entry_point`, `data_access`,
`business_rule`, `configuration`, `ui` and `unknown`.

This is a reading of the code's shape and the first step toward business-rule
extraction. It is not ownership: a file that runs a query is doing data access,
and the map says nothing about who is responsible for it. A file with no signal
is `unknown`, which is a result rather than a gap.

## A finding's identity does not move with its line

Every finding and every risk row carries `fingerprint`, `stable_id` and
`identity_collision`. The identity is the shape that produced the item: the rule's
title, the nearest definition at or above the line, and the excerpt with comments
removed, whitespace collapsed and every literal value replaced by a placeholder.

The file path and the line number are not in it, so an inserted line, a renamed
file or a rotated secret does not create a new finding. Two copies of one shape in
two files are still two findings: each carries `identity_collision: true` and a
suffix derived from its own place - the file, and the copy's order in a file that
holds more than one - which is the one case where the engine cannot tell a move
from a copy. `identity_status` says `collision` there and `unique` everywhere else,
`identity_occurrences` says how many items share the shape, and `identity_note`
names the places involved. The engine states that limit rather than picking one of
the copies: `docs/FINDING_IDENTITY.md` has the rule, its cost and the measurement.

## When a table is shorter than its count

Three tables can be truncated for size: dependencies, compatibility findings and
the ranked findings list, each at 1,000 rows. When that happens the table says
so on the page: "Showing the first N of M". The counter is always the full M.
A table is never silently shorter than the number above it.

## One value, one finding

A secret is counted once. The finding holds the literal; the other places that
read the variable, or repeat the same literal, are attached to the finding's
evidence as use sites, with their line numbers and the code on that line. Two
different values are two findings. This is the same rule as the evidence-node
model in `docs/PROBABILITY_MODEL.md`: one value, one evaluation, however many
places it is used.

## How this is held

`tests/test_v110_summary_truth.py` asserts, on a browser-extension fixture and
on a VB6 fixture, that every counter equals the length of its collection and
that the page prints that many rows. The tests fail on the tree before commit
`b41e4e2`.

## The mark a hidden value carries

Where a value was replaced, the report prints `[REDACTED-1]`, `[REDACTED-2]` and
so on: one number per distinct value within one engagement, the same number
wherever that value appears, and a new number only for a value not seen before
in that engagement. The number is not derived from the value in any way, and the
report carries no fingerprint of it: the keyed fingerprint and the number live
in the evidence register (`redaction_marks`), keyed per engagement.

Two consequences the report states about itself, in its `redaction` block and on
the page:

- a number is meaningful only inside its own engagement, and is never comparable
  across engagements or clients;
- a report written before this scheme carries `[REDACTED]` with no number, so a
  new number beside an old mark is not a changed value.

A bundle is written for an engagement or it is not written: the writer refuses
one that has neither an engagement nor an explicit `unlabeled` choice, and the
command requires `--engagement <name>` or `--unlabeled`. An unlabeled run prints
the plain marker and says so; it never invents a number. Opening an engagement is
its own step (`blackbox engagement create`), so a mistyped name is refused rather
than opening a second sequence. `docs/REDACTION-MARKS.md` states the rule, the
pinned definition of the value that is fingerprinted, and what the scheme cannot
do.

## Coverage has three levels, and the report names which one each file got

`files_analysed` counts files that at least one rule read. A file whose language
is identified but for which no rule exists is counted in `files_discovery_only`,
not among the analysed ones: identifying a file is not analysing it. Everything
else is in `files_not_analysed`, and `not_analysed_reasons` gives the reason per
extension, because a count tells the reader a file was skipped and only the
reason tells them whether anything could have read it. A `.inc` that carries no
PHP, C/C++ or Classic ASP marker stays `Unknown` with that sentence attached;
it is never dropped from the file list.

## What is not a finding

A property of the file is not a risk in the system. `VERSION 5.00` is evidence
that a file is a VB6 form and it says nothing about what could go wrong, so file
formats are named on the file record and never become compatibility findings.
The same rule applies to values: `NOT-A-REAL-PASSWORD` is a placeholder, and a
placeholder is reported as a sample configuration value at low severity with no
rotation instruction, because claiming a live credential there would be false.
The value is still located, still redacted, and still counted; only the claim
changes.

## Evidence travels with the finding

A finding that needs more than one line to be understood carries those lines in
its evidence item: a `trace` list of `{role, line, excerpt}` and a one-sentence
`claim` that states the limit of what was proven. `docs/FINDING_FAMILIES.md`
defines the three families that use them and what each one refuses to report.

## What the report does not promise

The counts are counts over the files the tool read, not over the project. The
coverage block states how many files were not analysed, and a conclusion that
the code is compatible, or that nothing was found, is not supported where
coverage is incomplete. Nothing in the report measures accuracy: no runtime was
executed and no comparison against a known answer exists.

## Two graphs, two questions

The report carries both, and neither is derived from the other.

`dependency_graph` is the import layer: one edge per import statement, resolved
to a file in the tree or to an `ext:` node when the target is outside it. An
import that matches more than one file in the tree - a source copy and a vendored
copy of the same package - is one statement and one edge per candidate, each edge
carrying `ambiguous: true` and `candidates` with every path the name could mean.
The graph never picks one of them: a chosen copy would be an invention, so the
ambiguity is reported. It answers which file needs which file, and it is what the
export and the page have always read.

`call_graph` is the call layer, and it exists for Python only. One edge per call
that resolves to a definition in the tree, carrying the caller's qualified name,
the callee's name, the file and the line. It answers which function calls which.
A call that cannot be resolved statically is not an edge: an attribute call
whose receiver type is unknown, a name bound by an import, a builtin, a name the
tree does not define, a call in a file that did not parse. Each is listed with
its reason and counted in `call_graph.unresolved`, and the same count is in the
summary as `unresolved_calls`. The extractor is `ast`, not a pattern, which is
why it covers one language exactly instead of five approximately.

`call_graph.json` is the artefact: nodes, resolved edges, and the unresolved
count by reason. The full list of what could not be followed stays in
`report.json` under `call_graph.unresolved.items`.

## Every number says what it rests on

The report carries one provenance block and every number references it by
`provenance_id`, with its numerator, denominator and unit beside the id. The four
states are `measured_this_run`, `carried_verified`, `unverified` and `stale`; an
unverified number is not printed at all and the reason stands where it would be.
`docs/REPORT_PROVENANCE.md` is the contract, and
`tests/test_v189_provenance_contract.py` holds its four locks. The rule that
matters most here: the counts in this file are measurements, and a measurement is
invalidated by a change in the tree, the engine or the config, not by a date.
