# Call resolution: the measurement on five legacy systems, and its accuracy sample

Status: written 26 December 2026, engine 0.8.6, from the run of 25 December 2026.

These are two register rows for the capability `docs/CAPABILITY-BASELINE.md` already
carries as **Ownership / Call Graph**. They are not new capabilities and they do not
enter that matrix: its rows are the owner's six in his order, and
`tests/test_v129_capability_baseline.py` holds them there. A measurement of a row is
written here and cited by the row it measures, which is the same shape
`docs/EVIDENCE-CASES.md` uses for its own register row.

## The rule these rows obey

A number may not claim more than was looked at (`docs/LANGUAGE_COVERAGE.md`). So every
share below names its tree, its population and its denominator, and a commit that was
not recorded is written as not recorded rather than filled in with a plausible one. A
share is a property of the tree it was measured on. It is not a property of the
language, and nothing here is a statement about a system that has not been read.

## Row one: call resolution on five legacy systems

| Field | The row |
| --- | --- |
| Capability | Call resolution over a whole tree: which call sites the engine resolves to a definition, and why it refuses the rest |
| Claim type | structure. The product of the row is a share of call sites resolved, not a claim about execution and not a claim about behaviour |
| State | measured, and partial. Partial because no tree carries a recorded commit and no test holds the numbers |
| Numerator / denominator | call sites resolved / call sites resolved plus call sites refused for a reason inside the code, per tree. Refusals the engine classes as external, `builtin` and `outside_module`, are reported apart and excluded from the denominator |
| Named refusals | `attribute_call`, `outside_module`, `builtin`, `unknown_name`, `dynamic_callee`, `local_binding`, and per language `constructor_unknown`, `unknown_class`, `variable_binding`, `imported_alias`, `ambiguous_definition`. Every refusal is counted once by its reason, and each reason list sums to the total it belongs to |
| Provenance requirement | the repository the tree came from, the population class (project code, with vendor, tests and generated code held apart), the commit where one was recorded, and the denominator definition inside the row |
| Security surface | the analysis reads a local clone. No network, no execution, no writes to the tree |
| Kill condition | withdraw the row if a re-run on the same trees at recorded commits does not reproduce the shares, or if any refusal reason list stops summing to its own total |
| Test | none holds these numbers. The mechanism is held by `tests/test_v118_call_graph.py`, `tests/test_v131_ruby_call_graph.py`, `tests/test_v132_go_call_graph.py`, `tests/test_v153_java_call_graph.py` and `tests/test_v154_php_call_graph.py`. The measurement has no test, and the row says so rather than borrowing theirs |
| Cost | one run per tree, minutes each |

### The five shares

| System | Language | Resolved | Refused, internal reason | Denominator | Share | Refused, external (excluded) |
| --- | --- | --- | --- | --- | --- | --- |
| boto | Python | 1,132 | 9,737 | 10,869 | 10.4% | 2,608 |
| ruby-sass | Ruby | 1,161 | 7,135 | 8,296 | 14.0% | 749 |
| fleet | Go | 441 | 1,473 | 1,914 | 23.0% | 1,754 |
| struts1 | Java | 4,800 | 14,211 | 19,011 | 25.2% | 31 |
| PHPExcel | PHP | 2,791 | 14,352 | 17,143 | 16.3% | 4,293 |

Each row sums: resolved plus internal refusals is the denominator, and the external
refusals sit outside it and are counted separately. The five shares are five numbers
about five trees. The range they happen to form is not a range over languages.

### The inventory for the same five trees

The inventory obeys one equation, and the equation is the row: total present = analysed
+ walked but not analysed + not walked. Every row of the five sums, and two of them are
worked through here because their unanalysed files were named rather than summarised.

- boto: 954 present = 741 analysed + 192 walked but not analysed + 21 not walked
  (`bin/`). The 192 are named by extension (`.rst` 169, no extension 7, `.txt` 6,
  `.doctest` 6, `.pdf` 1, `.css_t` 1, `.conf` 1, `.in` 1) and by kind (plain text 164,
  unidentified 9, CSS 5, Markdown 4, JavaScript source 4, repository control 2, licence
  text 2, PDF 1, JSON-like that does not parse 1). Both lists sum to 192.
- PHPExcel: 834 present = 455 analysed + 379 walked but not analysed.
- fleet: 1,090 present = 997 analysed + 93 walked but not analysed, after the skip-name
  fix that moved a file called `build` from not walked into walked but not analysed.

### What is not recorded, and is not guessed

None of the five trees carries a recorded commit. The repository is named, the commit is
unknown, so a reader cannot reproduce these runs on the same tree, and a re-run today
would measure today's tree and produce different numbers. This is the same defect
`docs/CAPABILITY-BASELINE.md` records against its discourse and gitlab-shell rows, and it
is recorded here the same way rather than repaired by a guess. Recording a commit per
tree, or a digest of the tree, is what turns this row from partial into one that can be
checked.

## Row two: the accuracy of the edges the engine resolves

| Field | The row |
| --- | --- |
| Capability | The accuracy of a resolved edge: when the engine says a call site resolves to this definition, is that definition the right one |
| Claim type | structure, one step removed. The row judges the engine's own output, not the tree |
| State | measured, and partial. Partial because the labels are the analyst's own, the labelled rows are not in this tree, and no test holds the number |
| Numerator / denominator | 149 correct / 150 resolved edges checked, 30 per repository |
| Named refusals | none used. `cannot_tell` was admitted only where the source line does not determine the target either way, and in all 150 rows the line determined it. A row that was determinable and wrong was labelled `wrong`, not `cannot_tell` |
| Provenance requirement | each row carries the call site (file, line, and the source line) and the resolved target (file, line, and the definition line), so any row can be checked in seconds without re-running anything, and any label can be overturned by the owner |
| Security surface | the labels were read from the report and the tree. Nothing was executed |
| Kill condition | withdraw the row if a row cannot be checked from the lines it carries, or if the sample cannot be reproduced from committed rows |
| Test | none. The labelled rows were delivered as CSV files outside this tree and are not committed, so the row is not reproducible from the repository |
| Cost | 150 judgements |

### The sample

| System | Rows | Correct |
| --- | --- | --- |
| boto | 30 | 30 |
| ruby-sass | 30 | 30 |
| fleet | 30 | 30 |
| PHPExcel | 30 | 30 |
| struts1 | 30 | 29 |

The single wrong row is `src_java-026`. `TagUtils#computeURLWithCharEncoding` calls
`this.encodeURL(key, charEncoding)` with two arguments. `TagUtils` declares
`encodeURL(String)` at line 576 and `encodeURL(String, String)` at line 590, and the edge
resolved to the one-argument definition. The Java resolver matches by name and discards
arity, so every overloaded method in a Java tree is a coin flip between its definitions.
That is a mechanism defect, not a sampling accident, and it is why the node key comes
before the symbol table in the Java work.

### What 149 of 150 does not mean

- It is precision on the edges the engine chose to resolve, and 112 of the 150 rows are
  same-file name matches, which are the easiest edges in the tree.
- It says nothing about the calls it refused, and the refused calls are the majority in
  every one of the five trees.
- The Ruby 30 of 30 is an accuracy about calls that never leave their file: in ruby-sass,
  0 of 3,837 resolved edges cross a file boundary.
- The Go 30 of 30 is mostly an accuracy about vendored code: the sample was drawn from
  the whole repository, where 82.4% of resolved edges are vendor edges, so it is not the
  accuracy of the project code that the resolution share measures.
- The labels are the analyst's, not an independent party's. Each one carries the lines it
  rests on, which is what makes it checkable, and checkable is not the same as
  independent.

## What would make these rows whole

1. A commit, or a digest of the tree, recorded per repository, and a re-run on those
   trees so the five shares are reproducible.
2. The 150 labelled rows committed, so the accuracy row can be checked from the
   repository rather than trusted from a report.
3. An independent labelling pass, on a sample stratified to cross-file edges rather than
   drawn in proportion to the population, because that is where a wrong target costs
   most.
4. A test that fails when a number in this document drifts from a recorded run. Until it
   exists, this document is a record of a measurement, not a baseline the code holds.
