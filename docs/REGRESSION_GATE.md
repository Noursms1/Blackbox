# BLACKBOX Regression & Evidence Integrity Policy

The OldSupply fixture (`tests/fixtures/oldsupply`) is not a demonstration. It is
the project every engine change is measured against, because it has already
caught four defects in the engine itself: files that were never read, a file
format turned into a security risk, a credential reported where there was only a
placeholder, and three missing analysis families.

| Requirement | How it is verified |
| --- | --- |
| The full OldSupply run | automated test |
| Golden comparison | automated test |
| Added and removed findings and risks reviewed | golden diff plus review |
| Secret leakage prevented across the whole report | automated full-report scan |
| Evidence, Claim and Confidence preserved | automated assertions |
| Nothing unproven turned into a fact | positive and negative regression tests |
| Intentional differences documented | Change Log entry with approval |

## Acceptance rule

**No change to the analysis engine is accepted if it produces an unexplained
difference in the OldSupply results, or exposes a sensitive value in any section
of the report.**

## Regression protection is not proof of correctness

The fixture protects against the return of the defects it found. It does not
prove that the engine has none: a project that has never been seen can still be
misread, and a defect no rule looks for cannot be caught by a comparison.

## What each row means here

- **The full run** is `tests/test_v120_regression_gate.py`: the fixture is
  analysed and the report compared with `tests/golden/report_oldsupply.json`
  field by field, with `tests/test_v116_report_equivalence.py` covering both
  inputs section by section.
- **Golden comparison** includes the probability view
  (`tests/test_v112_occurrence_equivalence.py`) and the ledger goldens.
- **Added and removed findings** are a review step: the entry names the finding,
  its file and line, and why the evidence supports it or refuses it. A changed
  count is not a result.
- **Secret leakage** is scanned across every artefact of the bundle, not only the
  finding's excerpt.
- **Evidence, Claim and Confidence** are asserted on every ranked finding: an
  evidence id that resolves, a claim from the vocabulary, and a confidence
  inside its bounds.
- **Nothing unproven** is held by the negative tests of each family: a bare `&`,
  `/` or `ROUND`, a parameterised statement, a guarded division and a rounded
  value that is only displayed all report nothing.
- **Intentional differences** are documented in `CHANGELOG.md` with the commit,
  before the change is accepted. "The golden changed" is never the explanation.

## When the goldens may be re-taken

Only in the change that alters the result on purpose, and only with the diff
explained item by item. Re-taking a golden to make a failing test pass, without
saying what moved, is the one thing this policy exists to stop.

## The standing gates added for evidence integrity

`tests/test_v124_invariants.py` holds the relations that must survive any future
change. Each one is a defect that was found once:

| Gate | The defect it prevents |
| --- | --- |
| every claim is one the engine declares, and the export ships the same vocabulary | a word drifting between the engine, the report and the export |
| `claim: none` never carries `reachability_established`, `execution` always does | a number claiming a reach the graph does not have |
| without execution evidence the probability never exceeds the reachability estimate | a graph path raising the probability of execution |
| a high or medium impact names a proven reach entry | an impact level with nothing under it |
| a screen that is itself affected is never in the list of screens that reach | a file counted as reaching itself |
| an owner fact is either answered with a source or NOT PROVIDED | a missing fact becoming a zero or a guess |
| two runs of the same project are byte-identical | a result that depends on the run |

`tests/test_v125_calibration.py` holds the calibration harness: the arithmetic,
determinism, the hashed inputs, and that the corpus states what its traces are.

## Checks that are advisory, not gates

Merges go on the project's own checks: the suite on Python 3.11 and 3.12, and the
execution gate workflow. The ECC results that appear on a pull request are
advisory. The owner ruled on this on 25 December 2026, and the four results mean
what is written here, so the next pull request does not re-litigate them:

- **`hosted promotion readiness: pending`** is an integration constraint, not a
  result on the code. The app cannot publish a check because Checks read and
  write is not enabled, or not approved by the installation owner. Do not request
  that permission in order to clear a pending result.
- **`benchmark readiness: neutral at 0/7`** is `not_applicable` here. The seven
  areas are a generic list and not all of them mean anything for Blackbox, and
  manufacturing files to satisfy the bot would be the tool agreeing with itself,
  which is the failure this repository exists to avoid. Do not chase 7/7.
- **`security evidence: pass`** means the scanner found no missing
  security-evidence signal in the changed files. It does not mean the change is
  safe, and it does not mean an evidence artifact exists.
- **The apparent contradiction between the last two is expected.** The
  security-evidence gate passes because it looks for a missing signal in the diff
  and finds none; the benchmark table reports evidence missing because it looks
  for an added artifact in the diff and finds none. Both are right about
  different scopes. A pass does not imply an artifact.

If ECC ever becomes a gate, the write permission is the prerequisite and the
neutral result then needs either explicit acceptance or genuinely relevant
evidence. That is the owner's decision, and it has not been made.

## Re-measurements of the report goldens

A golden is re-taken only with the reason written here, and the reason names
what moved rather than what the test wanted.

| Date | Golden | What moved, and why |
| --- | --- | --- |
| 2026-12-21 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | Findings and risk rows gained `fingerprint`, `stable_id` and `identity_collision`: a finding's identity is the shape that produced it, not its line. Additive only; no title, line, severity or count moved. |
| 2026-12-21 | same two | The report gained `responsibility_map`: one entry per analysed file with the roles its text shows, each with line, signal and basis, and a primary role or `unknown`. No finding, risk or counter changed. |
| 2026-12-21 | same two | The report gained `references_not_checked`: a connection string that names a configuration file the tree does not contain is recorded there with its reason instead of becoming a finding. Both fixtures reference no such file, so the list is empty and nothing else moved. |
| 2026-12-21 | same two | `call_graph` gained a `reachability` section: entry points, reachable and unreachable definitions, the frontier by reason, and the split by directory. Both fixtures hold Python only and no `main`, so no node, edge or finding changed. |
| 2026-12-21 | same two | `call_graph.stats` gained `definitions_redefined`: a qualified name defined more than once (a Go build-tag variant, a reopened Ruby class) is one node, and this counts the definitions that left out. Both fixtures have none, so the value is 0 and nothing else moved. |
| 2026-12-21 | same two | The call layer gained Go, so `call_graph.method` states the Go rule beside the Python and Ruby ones. No node, edge, count or finding changed: neither fixture holds a `.go` file. |
| 2026-12-21 | same two | The call layer gained Ruby, so `call_graph.method` now states both parsers, and `call_graph.stats` gained `files_by_language` and `definitions_by_language`. Both fixtures hold no Ruby file, so their counts are Python only and no node, edge or finding changed. |
| 2026-12-21 | same two | Two counters added and no finding changed: `summary.truncated_files` and `coverage.truncated`. A file over the input budget is now read up to the budget and flagged instead of refused whole, so the report says how many files were read in part. Both fixtures are far below the budget, so both counts are zero and every existing field is unchanged. The diff is exactly those two keys. |
| 2026-12-21 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | `dependency_graph.stats` gained `modules_placed`, `modules_ambiguous` and `modules_unplaced`: an import that names a module of the tree now resolves to that module's file, so the graph can say how many edges it placed, how many matched more than one file, and how many name a module the tree does not contain, with the standard-library share of that last count stated separately (`modules_unplaced_standard_library`). Neither fixture holds a module of its own (VB6 and COBOL files), so all placed and ambiguous counts are 0 and every unplaced edge is unchanged. No node, edge, count or finding moved; the diff is exactly those four keys. |
| 2026-12-21 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | The report gained `vb6_dependencies`: one row per VB6 dependency with the source of every field, and `installation` and `runtime_reachability` as `NOT_PROVEN` on every row. `legacy_sample` holds one `.vbp` with one reference, so it gains one row (`OLE Automation`, 2.8, its GUID, artefact not in the tree); `oldsupply` holds no `.vbp`, so its section is empty and its stats are zero. `legacy_sample` is a synthetic fixture, and a synthetic fixture is not a substitute for a real VB6 tree. No finding, risk, edge or count moved; the diff is exactly the new key. |
| 2026-12-23 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | `dependency_graph` edges gained `ambiguous` and `candidates`, and each edge's evidence record gained `edge_ids`: an import that matches more than one file in the tree is now one edge per candidate, each edge naming every path the name could mean, instead of one edge to an `ext:` node. `dependency_graph.stats` gained `import_count` and `ambiguous_edges`, and `summary` gained `graph_imports` and `graph_edges_ambiguous`, so the statement count and the edge count are stated separately. Neither fixture carries two copies of a module, so no edge count moved: `oldsupply` keeps its 3 edges from 3 statements and `legacy_sample` its 12 from 12, both with 0 ambiguous edges. The diff is exactly those keys. |
| 2026-12-23 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | Findings, risk rows and evidence items gained `identity_status`, `identity_occurrences` and `identity_note`: the id now says whether it is the shape alone or carries the place, how many copies share the shape, and which places they are. Additive only; no title, line, severity, count or existing identity moved, and the two fixtures hold no duplicated shape, so every status is `unique`, every count is 1 and every note is empty. |
| 2026-12-23 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | The report gained `guard_coverage`: every install function in the tree, its direct callers, the bootstraps that carry it to a child process, every process boundary the tree starts, and a verdict per path with its reason. Neither fixture holds Python, so both sections are empty and every count is zero; the diff is exactly the new key. |
| 2026-12-23 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | The report gained `data_file_keys`: the data files of the tree, the keys each defines, the function and line of every key read, the entry point that reaches each reader, the keys nothing reads, and the functions in the same file that read a different object. `legacy_sample` holds no data file, so its section is empty and its stats are zero; `oldsupply` holds one JSON fixture with 25 keys and no Python, so its section lists the file with 0 readers. No finding, risk, edge, count or existing section moved; the diff is exactly the new key. |
| 2026-12-23 | `tests/golden/ledger_list.json`, `tests/golden/ledger.sarif` | The ledger's items are keyed on the finding's shape instead of its path. On `legacy_sample` the old key stored five items for seven findings, because two pairs of different findings shared a line and the old key merged each pair; the golden now holds seven. Items gained `identity_scheme`, `identity_shape`, `identity_status` and `identity_occurrences`, the CSV gained the same four columns, and every `partialFingerprints` value in the SARIF is the new id. The reasons are in `docs/FINDING_IDENTITY.md`. |

| 2026-12-23 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | `data_file_keys.stats` gained `dependence_rows`, `dependence_known` and `dependence_unknown`: every attached key read now carries what a missing value produces and what the program then does, and the three counters state how much of that was established and how much was left unknown. Neither fixture reads a data file's keys from code, so all three are 0 and every existing field is unchanged; the diff is exactly those three keys. |

| 2026-12-23 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | `data_file_keys.stats` gained `key_reads_unattached_by_cause`: a key read whose document cannot be traced is now counted by cause instead of only in total. Neither fixture has a Python read whose document is untraced, so the map is empty in both and every existing count is unchanged; the diff is exactly that key. |

| 2026-12-23 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | YAML and TOML data files are read by a parser (`yaml.compose_all`, `tomllib`) instead of an indentation and section scan, so each record's `parser` field names the parser and its version. Neither fixture holds a YAML or TOML file, so no key, count or section moved and the goldens are unchanged; the row is here because the field's meaning changed for a format neither fixture carries. |

| 2026-12-23 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | `data_file_keys.limits[1]` moved: the section no longer says YAML and TOML are read by an indentation and section scan, because they are read by a parser now. The limits list is part of the report, so the sentence is part of the golden. The diff is exactly that one string in both files; no key, reader, count or finding moved. |

`tests/test_v130_input_budget.py` holds the behaviour the two counters describe.

| 2026-12-25 | `tests/golden/ledger_list.json`, `tests/golden/ledger.sarif` | The ledger's items gained `provenance_id`, `provenance_state` and `provenance_reason`, the CSV gained the same three columns, and every SARIF result carries them under `properties`. A scan records neither the engine commit nor the tree manifest, so every item reads `unverified` with `scan_provenance_not_recorded`. Additive only; no id, score, status or fingerprint moved. |
| 2026-12-25 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | The version moved to 0.8.7, and the goldens carry it twice: `product.version` and the first `limitations` sentence. The diff is exactly those two strings in each file; no finding, risk, counter or section moved. |
| 2026-12-25 | `tests/golden/report_oldsupply.json`, `tests/golden/report_legacy_sample.json` | The report gained `provenance`, `measurements` and `capability_measurements`, and the goldens do **not** carry them. They are run identity in the same sense `analysis` is - the measurement date, the engine commit that is running, and the state a carried number resolves to against that engine - so `tests/golden_support.stable` drops them from both sides. Their content is pinned instead by `tests/test_v189_provenance_contract.py`, which injects the clock and the engine identity. A golden that recorded the engine commit would fail on every commit and prove nothing. |
