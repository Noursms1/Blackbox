# BLACKBOX capability baseline

This file is the baseline every future addition is measured against. It records
what the product proves today, in the words the owner used, and it holds the
limits of each capability beside the capability itself.

It is not a description of what BLACKBOX might do, and nothing in it may be
quoted without its row.

## Where the evidence lives

Two repositories carry the evidence this matrix rests on.

- **This repository, `Noursms1/Blackbox`**: the call graph, the recorder, the
  comparison and the calibration harness. Every test named in a row below is in
  `tests/` here.
- **`Noursms1/curated-arsenal`, commit `51deeeb`**: the SEC-SECRET detector's
  precision baseline, `docs/SECRET-PRECISION-BASELINE.md`. This repository
  contains neither that detector nor its corpus, so the Secret Detection row
  cites that baseline and does not re-verify it.

## The matrix

State words: **available** (usable today inside the scope named), **python only**
(the mechanism exists for Python and no other language), **re-scan only** (it
compares runs and says nothing about a first one), **blocked** (not usable).

<!-- capability-matrix:start -->
| Capability | State | What is proven | What it does not prove | Evidence | Next step |
| --- | --- | --- | --- | --- | --- |
| Secret Detection | available | Available in the four programs that have repositories in scope. Zero false positives on the 7,034-line test, with positive controls, so a positive result deserves human review. | Does not establish recall, and does not establish general accuracy for all secret types. Success on these samples is not a measurement on another repository. | external:Noursms1/curated-arsenal@51deeeb:docs/SECRET-PRECISION-BASELINE.md (not verified from this repository) | Measure recall against a corpus with known secrets before any claim beyond precision on these samples. |
| Ownership / Call Graph | available | The call relations the engine can analyse in Python (read from `ast`), in Ruby (read from `tree-sitter-ruby`), in Go (read from `tree-sitter-go`), in Java (read from `tree-sitter-java`), in PHP (read from `tree-sitter-php`) and in C# (read from `tree-sitter-c-sharp`) and in PL/SQL (read from `tree-sitter-plsql`): the caller's qualified name, the callee, the file and the line, with every unresolved call counted by its reason. | Does not prove ownership or organisational responsibility. Covers no language beyond those seven, a call it cannot resolve is not evidence that no call exists, and a Ruby call with a receiver is never resolved, not even `self` or a constant the tree defines. Resolution is narrow by rule, and the share it resolves depends on the tree. Every figure below names the tree it was measured on and the commit where the commit was recorded; where it was not recorded, the row says so, because a file count is not a commit and a tree can be changed under it. Python resolves a bare name in the caller's own scope, and an attribute call through a module of this tree that the file imported, and nothing else: on curated-arsenal at `baadd9f` (668 files, 8,931 definitions, 63,383 call sites) it resolves 14,476 edges, 22.8%, and counts 48,907 refusals by reason (35,095 attribute_call, 12,119 builtin, 1,208 imported_alias, 234 local_binding, 167 unknown_name, 63 ambiguous_definition, 21 dynamic_callee). The figures this row carried before (`71c8d9a`: 3,981 of 26,356 over 3,994 definitions in 324 files, 15.1%) measured an older tree with an older engine and are not comparable with this one; the changelog entry keeps them with that note. Ruby is same-file and same-class only, and it is measured on two trees that are reported as two trees rather than as one figure. The first is a discourse checkout of 4,660 files **whose commit was not recorded**: lib 9.13% of 54,143 call sites, app 4.63% of 40,395, lib and app together 7.21% of 94,538, plugins 2.89% of 205,596, spec 0.04% of 159,681, and spec code is not product code. **Those discourse figures are unverified against a current tree.** A re-measurement was attempted on 25 December 2026 and did not complete, because the clone does not fit one measurement step, so there is no current figure and none is substituted for it; `CHANGELOG.md` carries the same note with its date. The second tree is sinatra/sinatra at `2e3f791` (147 files, 1,062 definitions): 378 of 14,400 call sites overall, 2.63%, and 165 of 1,119 in `lib`, 14.75%. The overall figure counts the tree's test and examples directories, which carry 6,701 of those 14,400 call sites and almost none of the resolution, so the `lib` figure is the one to set beside the other languages, and any printing of the overall figure names that population. Go resolves a bare name inside a package, and a call through an import path that the module in this tree defines, and nothing else: 15.92% of 10,905 call sites on gitlab-shell (183 files, 1,194 definitions) and 11.97% of 66,559 on gitlab-runner (990 files, 976 parsed, 14 unparsed, 9,489 definitions), **both at commits that were not recorded**; fresh runs on today's trees give 1,768 of 11,080 on gitlab-shell at `c4b9832` (184 files, 1,210 definitions, 15.96%) and 7,985 of 66,501 on gitlab-runner at `27dbb25` (990 files, 976 parsed, 14 unparsed, 9,452 definitions, 12.01%), which are two trees and are reported as two trees rather than as one row. Reachability from the entry points named `main` and `init`: 88 of 1,194 definitions in gitlab-shell (7.37%) and 166 of 9,489 in gitlab-runner (1.75%), with what cut the walk short counted as the frontier by reason. Java resolves a bare name and `this.m()` inside the class that declares it, a static call on a type this tree defines, and `new Type()` when the tree declares a constructor, and nothing else: on google/gson at `e44a74a` (271 files, 5 unparsed, 3,893 definitions, 24,602 call sites) it resolves 3,918 edges, 15.9%, and counts 20,684 refusals by reason (13,752 attribute_call, 4,795 unknown_name, 1,333 unknown_class, 782 constructor_unknown, 19 builtin, 3 super_call). PHP resolves a function in the caller's own namespace, `$this->m()` and `self::m()` inside the class that declares it, a static call on a type this tree defines (same namespace or named by a `use` import), and `new Type()` when the tree declares a constructor, and nothing else: on symfony/console at `eb4702f` (403 files, none unparsed, 3,964 definitions, 24,767 call sites) it resolves 5,924 edges, 23.9%, and counts 18,843 refusals by reason (9,196 attribute_call, 5,601 unknown_name, 2,009 builtin, 1,376 constructor_unknown, 331 unknown_class, 282 dynamic_callee, 48 parent_call). C# resolves a bare `M()` and `this.M()` inside the type that declares it, `Type.M()` on a type this tree defines (named by the same namespace, a `using` namespace, or a `using` alias), `new Type()` when the tree declares a constructor, and `new Type().M()` where the receiver's type is written at the call site, and nothing else: on JamesNK/Newtonsoft.Json at `52fa3ae` (951 files, none unparsed, 8,389 definitions, 47,904 call sites) it resolves 12,959 edges, 27.05%, and counts 34,945 refusals by reason (17,285 unknown_class, 12,571 attribute_call, 2,370 generic_call, 1,015 constructor_unknown, 844 unknown_name, 358 builtin, 322 base_call, 142 local_binding, 32 local_function, 6 dynamic_callee); on App-vNext/Polly at `2f2627d` (803 files, none unparsed, 4,904 definitions, 34,562 call sites) it resolves 4,750 edges, 13.74%, and counts 29,812 refusals by reason (12,012 attribute_call, 8,848 unknown_class, 5,530 generic_call, 1,238 unknown_name, 628 builtin, 532 local_binding, 492 constructor_unknown, 416 dynamic_callee, 100 local_function, 16 base_call). Those are two trees and are reported as two trees rather than as one figure. A C# receiver written in PascalCase can be a type or a property, so a receiver that is a field, a property or a local of the caller is refused rather than resolved into the type of the same name, and a C# overload set collapses to one node per name, which is what `definitions_redefined` counts. A vendored package, a replaced path, a generated definition, a name with build-tag variants, and a path outside the module are each refused and counted. PL/SQL resolves a bare `p()` that names a subprogram of the package the caller sits in, `pkg.p()` on a package this tree declares (with or without a schema in front of it), a call written with no parentheses, and a call inside a SQL statement, and nothing else: on mortenbra/alexandria-plsql-utils at `ada4875` (114 package files, 3 unparsed, 764 definitions, 7,188 call sites) it resolves 1,368 edges, 19.03%, and counts 5,820 refusals by reason (1,938 builtin, 1,626 unknown_package, 1,504 variable_binding, 637 attribute_call, 53 local_subprogram, 33 unknown_name, 26 type_constructor, 3 dynamic_callee); on utPLSQL/utPLSQL at `11b81f1` (190 package files, 26 unparsed, 2,548 definitions, 6,727 call sites) it resolves 2,650 edges, 39.39%, and counts 4,077 refusals by reason (1,987 unknown_package, 639 dynamic_callee, 600 builtin, 417 attribute_call, 276 variable_binding, 123 unknown_name, 30 local_subprogram, 5 type_constructor). Those are two trees and are reported as two trees rather than as one figure, and each share is over the calls in the files that parsed: 3 of the 114 package files and 26 of the 190 did not parse, contribute no call sites, and are stated as a file rate (97.37% and 86.32%) rather than folded into the share of calls. PL/SQL writes a subscript and a call in the same characters, so a name this tree declares as a variable, a parameter or a constant is counted as `variable_binding` rather than resolved; excluding those, the share is 24.07% and 41.08% on the same two trees, and both figures are published rather than one substituted for the other. A qualified name is a package member and a method call on a record in the same characters, so a parent this tree declares as a variable is `attribute_call`. A `.sql` script is a separate population and is not blended into these: on the 46 SQL*Plus scripts in alexandria-plsql-utils, 17 parse and 0 of 365 call sites resolve, because a SQL*Plus script is not a PL/SQL unit. | `tests/test_v118_call_graph.py`, `tests/test_v131_ruby_call_graph.py`, `tests/test_v132_go_call_graph.py`, `tests/test_v153_java_call_graph.py`, `tests/test_v154_php_call_graph.py`, `tests/test_v157_csharp_call_graph.py`, `tests/test_v161_plsql_call_graph.py`, `docs/DECISIONS.md` decisions 3, 4, 31 and 34 | Cross-package Go resolution is the next gain, then JavaScript and TypeScript, which the language plan puts next in the order; each further language arrives with its own extractor and its own test, and the row changes with each one. |
| Runtime Evidence / Recorder | python only | Real execution evidence from a Python run: the events, the digest of the tree it was recorded against, what the run watched, and the four states. | Does not prove non-execution when no event is present: a line outside the watched set is INSUFFICIENT_COVERAGE, never observed-not-executed. Sees nothing outside the interpreter, including a C extension, a child process or another language. | `tests/test_v126_runtime_recording.py`, `tests/test_v127_observability_gate.py`, `docs/INSTRUMENTATION.md` | A recorder for another language needs a mechanism that produces a real event first; none is claimed until one is recorded. |
| Compare | re-scan only | Explains a change between two runs of the same target, movement by movement, and marks whether the evidence behind each movement moved. | Adds no comparable value on a first scan. A movement is only meaningful once target drift is separated from tool-and-rules drift, and the tool cannot separate them for the reader. | `tests/test_v128_compare.py`, `docs/DECISIONS.md` decision 12 | Keep the drift separation explicit in every comparison a customer reads. |
| Calibration | blocked | Nothing about the product's probability. The harness exists and runs, and the probability is not calibrated. | Probability is not usable as the basis for a decision. The only corpus in this repository is synthetic, so no figure here rests on real runtime data. | `tests/test_v125_calibration.py`, `tests/fixtures/calibration/manifest.json` (kind: synthetic) | Stays closed until enough real runtime data exists. |
| Contained execution (synthetic workloads) | available | Contained execution (synthetic workloads): runs governed synthetic workloads in Docker and records their outcomes; CPU, memory and swap, pids, nofile, /tmp tmpfs, dropped capabilities, container user, read-only rootfs, and network mode are read back from docker inspect. | Limit: the wall cap is runner-enforced with wall_verified: false; host egress is not proven on the hosted runner; no imported or customer code has been executed through this path yet. | `.github/workflows/exec-gate.yml`, `tests/test_v2_exec_record.py`, run 51683267020 | Wall enforcement inside the container, and the host-level constraint when imported code arrives. |
| VB6 identity adapter | blocked | بيقرا سطور مراجع .vbp وبيطلع تبعياتها وأثرها. | متختبرش على شجرة VB6 حقيقية: الشجرة الوحيدة اللي اشتغل عليها عينة مصنوعة، والعينة المصنوعة مش بديل عن شجرة حقيقية. قراءات دمج الـProgID وقاعدة beside-the-project والـsetup payload والـregistry اشتغلت على مدخلات مصنوعة بس. | `tests/test_v138_vb6_dependency_identity.py`, `tests/fixtures/legacy_sample` (synthetic) | A real VB6 tree, before any claim of readiness. |
<!-- capability-matrix:end -->

## The rule on the four states

The four states are not synonyms, and absence of evidence is not evidence of
absence.

| State | What it says |
| --- | --- |
| `OBSERVED_EXECUTION` | an event was recorded at this line |
| `OBSERVED_NOT_EXECUTED` | the line was watched, and the run did not reach it |
| `NOT_OBSERVED` | no event was recorded, and nothing here says whether it could have been |
| `INSUFFICIENT_COVERAGE` | the run never watched it, so it says nothing either way |

A trace says what ran. It never says what could not have run. `NOT_OBSERVED` may
never be read, written or reported as `OBSERVED_NOT_EXECUTED`, and a file the run
never imported is `INSUFFICIENT_COVERAGE` whatever a reader wants it to mean.

## What BLACKBOX is today

BLACKBOX today is not an engine that hunts bounty vulnerabilities independently.
It is an assistant in specific parts of the research cycle: analysing available
repositories, reducing secret-detection noise, tracing calls and execution in
Python, and comparing re-scan results. Programs that provide no repository in
scope still need behavioural testing and manual review within the program's
rules.

## What that rules out

- **No claim goes wider than its row.** A capability is described only as its row
  allows, and no sentence outside this matrix may state a capability more broadly
  than the row it belongs to.
- **The next priority is wider language coverage in the call graph and the
  recorder.** Calibration stays closed until enough real runtime data exists.
- **The success of an analysis tool is not the success of finding a
  vulnerability.** A positive finding is a reason to look, not a result.

### Whose result it is

The hunting methodology decides what is worth analysing. The control gate
enforces whether a comparison is valid enough to move to the next stage.
BLACKBOX analyses the impact of what reached it, and it does not grant
legitimacy to a result that preceded its analysis.

The sentence that binds the product description, in English, is this one:

> The hunting methodology and control gates prevented invalid comparisons and
> preserved UNDETERMINED as a distinct state. BLACKBOX was not invoked because no
> valid divergence survived interpretation and reached impact analysis.

We do not say that BLACKBOX prevented a 429 from becoming a finding. The gate did
that, and a result that arrived before BLACKBOX was invoked is not BLACKBOX's
result to claim.

## How a future addition is added

A new capability enters as a row in the matrix, with all six columns filled and a
state from the four state words above. A row without evidence is not proven and
says so in its own row.

The row's limits bind the prose: adding a row is not a claim, and a capability
that has no row has no claim at all. `tests/test_v129_capability_baseline.py`
fails when a row is incomplete, when a state word drifts, when evidence names a
test that does not exist, when an external citation loses its commit or its
"not verified from this repository" marker, when the recorder row disagrees with
`docs/INSTRUMENTATION.md`, when the calibration row disagrees with the corpus in
`tests/fixtures/calibration/manifest.json`, when the four states drift from
`blackbox/trace.py`, and when a sentence anywhere in this file states a banned
claim without negating it.

## What this baseline is not

It is not a measure of commercial value, and it is not a promise of recall. It is
not a statement about programs that provide no repository in scope, and it is not
a substitute for the human review a positive result still needs.
