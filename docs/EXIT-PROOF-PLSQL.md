# Exit proof: the PL/SQL call layer

This is the written exit proof for the second slice of gate 4, the Oracle PL/SQL
call graph. It states what was claimed, what proves it, what the layer refuses by
name, and what the slice does not prove. A slice ends with this document, not
with the impression that it worked.

## The claim, and the row that carries it

PL/SQL is read by the call layer from a parse tree, and the layer answers four
call shapes while counting every other call by the reason it could not answer it.

One row supports that sentence: `docs/CAPABILITY-BASELINE.md`, **Ownership /
Call Graph**. No other sentence in the product may state the PL/SQL coverage more
widely than that row does.

## What was built

| File | What it does |
| --- | --- |
| `blackbox/callgraph_plsql.py` | Definitions and call sites from the `tree-sitter-plsql` parse tree, and the resolver with its own refusal reasons |
| `blackbox/callgraph.py` | PL/SQL in `LANGUAGES` with its parser, `plsql_texts` through `build_call_graph`, the resolver dispatch, and the per-language counts |
| `blackbox/scanner.py` | The three PL/SQL labels the detector writes (package specification, package body, standalone unit) reach the call layer as one language |
| `pyproject.toml` | `tree-sitter-plsql==0.1.0`, declared beside the module that imports it |
| `scripts/measure_call_graph.py` | `--lang plsql` for the package population and `--lang plsql-scripts` for the SQL*Plus population, and the reader the product uses rather than a UTF-8 read with replacement |
| `blackbox/plsql_grammar.py` | The one module that imports the grammar, owns its node and field vocabulary, and hands the layer a node with a type, children, a field, its text and its line |
| `requirements-plsql.txt` | The grammar pinned by version and by a sha256 per published artifact |
| `tests/test_v162_grammar_pin.py` | Four tests: the two declarations agree on a version, every artifact carries a hash, the installed package still matches the `RECORD` the wheel wrote, and one module imports it |
| `tests/test_v161_plsql_call_graph.py` | Nine tests: the shapes, every refusal, the spec/body scope, a subscript against a call, an unparsed file, the declared grammar, and the scanner path |
| `THIRD_PARTY-NOTICES.md` | The grammar's own licence text, with the sha256 the test recomputes, and the row that names it |

## Red first, then green

The fixture was written before the layer existed and run against the base commit
`d994690`. All eight tests it held then failed, for the reasons the change
removes:

```
FAILED tests/test_v161_plsql_call_graph.py::test_the_shapes_plsql_lets_this_layer_answer_resolve
FAILED tests/test_v161_plsql_call_graph.py::test_a_name_resolves_the_same_in_any_case
FAILED tests/test_v161_plsql_call_graph.py::test_every_call_it_cannot_answer_is_counted_with_its_reason
FAILED tests/test_v161_plsql_call_graph.py::test_a_local_subprogram_is_counted_and_not_resolved
FAILED tests/test_v161_plsql_call_graph.py::test_a_subscript_and_a_call_to_the_same_name_are_told_apart
FAILED tests/test_v161_plsql_call_graph.py::test_a_file_that_does_not_parse_is_counted_and_not_analysed
FAILED tests/test_v161_plsql_call_graph.py::test_the_grammar_is_declared_and_imported_by_the_module_that_uses_it
FAILED tests/test_v161_plsql_call_graph.py::test_a_plsql_project_reaches_the_call_layer_through_the_scanner
8 failed in 0.14s
```

Six failed on `TypeError: build_call_graph() got an unexpected keyword argument
'plsql_texts'`, one on the missing `PL/SQL` key in `files_by_language`, and one on
the grammar not being declared in `pyproject.toml`. With the layer in place the
same file passes, and it passes as nine tests rather than eight: the measurement
found a defect the fixture did not hold, and the ninth test is that defect.

**The defect the measurement found.** A package is two files. A variable or a type
declared in `pkg.pks` is in scope in `pkg.pkb`, and a resolver that read only the
file the call was written in called both missing code. On alexandria-plsql-utils
that was 6 `unknown_name` refusals to a package-level variable declared in the
specification of the package the call sits in. The fix merges a unit's state and
its types across its files in the index, and
`test_state_declared_in_the_specification_is_in_scope_in_the_body` fails without
it.

## The measurement

Two real trees, each named with the commit it was read at. The denominator is the
call sites this layer records, not the files.

| Tree | Commit | Package files | Unparsed | Definitions | Call sites | Resolved | Share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| mortenbra/alexandria-plsql-utils | `ada48755255df1be0bde6708adf243747c0000bd` | 114 | 3 | 764 | 7,188 | 1,368 | 19.03% |
| utPLSQL/utPLSQL | `11b81f1871cfd4be2826b919cfa5cf0f99b13bf1` | 190 | 26 | 2,548 | 6,727 | 2,650 | 39.39% |

Refusals on alexandria-plsql-utils, by reason: 1,938 `builtin`, 1,626
`unknown_package`, 1,504 `variable_binding`, 637 `attribute_call`, 53
`local_subprogram`, 33 `unknown_name`, 26 `type_constructor`, 3 `dynamic_callee`,
5,820 in total.

Refusals on utPLSQL, by reason: 1,987 `unknown_package`, 639 `dynamic_callee`,
600 `builtin`, 417 `attribute_call`, 276 `variable_binding`, 123 `unknown_name`,
30 `local_subprogram`, 5 `type_constructor`, 4,077 in total.

**What the denominator is, and what it is not.** The denominator is the call
sites recorded in the files that parsed. Three of alexandria's 114 package files
and 26 of utPLSQL's 190 did not parse, so they contribute no call sites at all: a
call in one of them is neither resolved nor refused, it is absent. Their rate is
a rate over files — 111 of 114, 97.37%, and 164 of 190, 86.32% — and it is stated
as a file count wherever it appears, never folded into the share of calls. The
share answers "of the calls this layer saw, how many did it answer", and a reader
who wants "how much of this tree did it see" has the two file counts for that.

The two shares are not one figure and are not averaged: a share depends on the
tree. utPLSQL is a test framework, and 639 of its refusals are `EXECUTE IMMEDIATE`
— it builds PL/SQL and runs it — which is the single largest reason its profile
differs from alexandria's.

**The share with the subscripts removed.** PL/SQL writes a subscript and a call in
the same characters, so `variable_binding` is in the denominator as a refusal.
Excluding it, the share is 1,368 of 5,684 on alexandria (24.07%) and 2,650 of
6,451 on utPLSQL (41.08%). Both pairs of figures are published; neither is
substituted for the other.

**The SQL*Plus population, measured apart and not blended.** The same grammar on
alexandria's 46 `.sql` scripts: 17 parse and 29 do not (37.0%), 365 call sites are
recorded and none resolves, because 310 of the refusals name a package the
population does not contain. A SQL*Plus script is input to SQL*Plus, not a PL/SQL
unit, and putting its 37% beside the 97.4% of the package files would be one
number about two different things.

Reproduce:

```
git clone https://github.com/mortenbra/alexandria-plsql-utils /tmp/alex
git -C /tmp/alex checkout ada4875
python scripts/measure_call_graph.py /tmp/alex --lang plsql --out /tmp/alex.json
python scripts/measure_call_graph.py /tmp/alex --lang plsql-scripts --out /tmp/alex-sql.json

git clone https://github.com/utPLSQL/utPLSQL /tmp/utplsql
git -C /tmp/utplsql checkout 11b81f1
python scripts/measure_call_graph.py /tmp/utplsql --lang plsql --out /tmp/utplsql.json
```

## The audit of the edges

A share says how many calls were answered, not whether the answers are right. The
edges were checked against the source text at the line each one records:

- **The callee's name is on the recorded line.** alexandria: 1,368 of 1,368.
  utPLSQL: 2,650 of 2,650.
- **A cross-package edge names the package near the line.** alexandria: 126
  cross-package edges, 126 with the package's name on the recorded line. utPLSQL:
  1,727 cross-package edges, 1,727 with the name on the line.

No edge in either tree rests on a name that is not in the source at the line the
edge records.

**What the remaining `unknown_name` refusals are.** On alexandria there are 33, and
every one of them names something the population does not contain: 26 calls to
`t_str_array`, a schema-level type created in `setup/types.sql` — a SQL*Plus
script, so outside the package population — 1 to `t_csv_line`, created in the same
script, 4 to APEX's `v()`, and 2 to Oracle Spatial types. That is the same finding
as the separate population, seen from the other side: a package that calls a type
created by an install script cannot be resolved by reading packages.

## What the layer refuses, by name

`variable_binding` (a bare name this tree declares as a variable, a parameter or a
constant: the expression is a subscript), `cursor_reference` (the same, for a
declared cursor), `attribute_call` (a qualified name whose parent is a declared
variable: a method call on a record or an object), `unknown_package` (`pkg.p()`
where `pkg` is not a package in this tree, which includes every `DBMS_*` and
`UTL_*` call), `unknown_name` (a name nothing in this population defines),
`local_subprogram` (a subprogram declared inside the caller), `type_constructor`
(`t()` where `t` is a type this tree declares), `builtin` (Oracle's own functions
and every aggregate, from a named list), `dynamic_callee` (`EXECUTE IMMEDIATE`),
`deep_reference` (deeper than schema.package.member), and `unparsed`.

Two refusals are PL/SQL's own, and they are the reason this slice is not a copy of
the C# one:

- **A subscript is written like a call.** `l_tab(i)` and `f(i)` are the same
  syntax. The layer refuses the first only when the tree declares the name as a
  variable, and resolves the second only when it declares it as a subprogram; a
  name declared as neither is `unknown_name`. The rule is scope, not spelling, and
  `test_a_subscript_and_a_call_to_the_same_name_are_told_apart` holds it.
- **A qualified name is a package member and a method call in the same
  characters.** `pkg.p()` and `rec.p()` cannot be told apart by the grammar. A
  parent this tree declares as a variable is `attribute_call`; a parent it
  declares as a package is resolved; a parent it declares as neither is
  `unknown_package`.

## What this does not prove

- **It is not ownership.** A call edge is a name that resolves to a definition in
  the tree. It says nothing about organisational responsibility.
- **It is not a call graph of the running program.** Dynamic SQL, `EXECUTE
  IMMEDIATE`, `DBMS_SQL`, object-type dispatch and `SELF` dispatch are outside it,
  and every one of them is counted rather than guessed. utPLSQL's 639
  `dynamic_callee` refusals are the clearest case.
- **A package the tree does not contain is not resolved.** `DBMS_*`, `UTL_*`,
  `APEX_*` and every other schema's code is `unknown_package`, which is the
  largest refusal on both trees. The tree's own packages are resolved across
  files; a call into another schema is not.
- **An overload set is one node per name**, and a package specification and its
  body declare the same subprogram twice: both are one node, and
  `definitions_redefined` counts the second declaration (577 of 1,341 on
  alexandria, 1,310 of 3,858 on utPLSQL). Those are not all overloads.
- **A call inside a local subprogram is recorded against the subprogram that
  declares it.** The alternative is an edge from a node that is not in the graph;
  this is the rule the C# layer already applies to a local function, and it is
  stated here rather than hidden.
- **A file that parses is not a file that compiles.** There is no semantic
  analysis, no name resolution against the data dictionary, and no check that the
  subprogram's signature matches the call's arguments.
- **The grammar is young and it shows.** 3 of 114 package files on alexandria and
  26 of 190 on utPLSQL do not parse at all. Its gaps are recorded by name rather
  than summarised: `@dblink` references and `LISTAGG(DISTINCT ...)`, which its own
  README calls deliberate gaps, fail in isolation here too; and in utPLSQL the
  parse stops at `treat(x as y).m()` (`source/api/ut.pkb`), `dbms_tf.table_t`
  parameters (`ut_suite_cache_macros`), `PRAGMA INLINE` (`ut_suite_manager`),
  `q'[...]'` literals in the reporter tests, `NONEDITIONABLE` in
  `ut_suite_cache_manager`, and `XMLELEMENT(NAME "ROW", ...)` in
  `ut_compound_data_helper`.
- **The share is a property of the tree.** 19.03% on alexandria and 39.39% on
  utPLSQL are two statements about two trees. Neither predicts a third tree.
- **It says nothing about behaviour.** No code was executed, no equivalence is
  claimed, and a resolved edge is not evidence that the call runs.

## The grammar is pinned, not owned

`tree-sitter-plsql` is 0.1.0, one release, first published 2026-12-16, and the
licence its wheel carries names a 2022 copyright held by the author of the
grammar it was forked from. Ownership would mean maintenance, releases and
licence responsibility for a chain of title that is not clean, so the product
does not take it: the grammar is pinned by version and by a sha256 per published
artifact (`requirements-plsql.txt`, checked by `tests/test_v162_grammar_pin.py`),
and it is reached through one adapter (`blackbox/plsql_grammar.py`) that owns the
package import and the node and field names the layer uses, so a change in the
grammar lands in one file.

The trigger for owning it is a real client corpus stopping on a grammar gap, and
even then a licence audit comes first. This is also gate 7's condition: a
component list whose ownership is not settled does not pass it, and this entry is
what that list will carry for this component.

## Rollback

One branch on top of `d994690`, and one patch series: the red fixture, the layer
with its row, and a changelog commit that names the layer's commit. Reverting the
series removes PL/SQL from `LANGUAGES`, the module, the scanner wiring, the
dependency, the notice row and the baseline row together, which is the shape the
language plan asks for: each language lands on its own and is reversible on its
own.
