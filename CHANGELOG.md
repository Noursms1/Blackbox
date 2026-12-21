# BLACKBOX changelog

Every change a customer can see, in plain language, with the commit it landed
in. Release tags, their test counts and the historical version table stay in
`docs/CHANGELOG.md`; this file records what changed and where, one entry per
change, in the order it landed.

`BASELINE:` commits are bookkeeping - they re-measure numbers after a change -
and are not listed here. Every other commit that changes the product is listed,
and `tests/test_v110_changelog.py` fails if one is missing.

## 0.8.5 — released

### Ranking and the call layer (engine, approved change)
- A file that cannot run no longer takes the top of the priority list. A documentation, configuration, data, form or project file scores the floor on the exposure axis, and the code tier leads the sort, so no severity or confidence can put a README above the source beside it. On curated-arsenal the top file was `data/engagements/README.md` at 7.5; it is now 54th at 3.75 and the top five are Python files at 7.5, the score they already had. A VB6 `.frm` keeps its exposure, because the event handlers in it are code that runs. `71c8d9a`
- The report carries a call layer beside the import graph: for Python, one edge per call that resolves to a definition in the tree, with the caller's qualified name, the callee's name, the file and the line, read from `ast` rather than matched with a pattern. On curated-arsenal that is 3,981 resolved call edges from 26,356 call sites over 3,994 definitions in 324 files. The import graph is unchanged and stays its own layer: 2,635 edges, 2,624 imports and 11 asset references. `71c8d9a`
- A call that cannot be resolved is counted, not invented. On curated-arsenal 22,375 calls are recorded as unresolved: 16,758 attribute calls, 4,955 builtins, 556 imported aliases, 59 local bindings, 36 unknown names and 11 dynamic callees, beside 14 files that did not parse and are listed with the error. `call_graph.json` is a new artefact, and `docs/EXPORT_SCHEMA.md` says why the export's `call_graph` field still restates the import layer instead of changing meaning under the same name. `71c8d9a`
- Tests hold both sides: `tests/test_v118_call_graph.py` pins the qualified names, the lines and every unresolved reason, including that a class-body name is not in reach of the methods of that class; `tests/test_v119_priority_code_first.py` pins that a README never ranks above a `.py` file with findings, that the Python file keeps 7.5, and that the VB6 form keeps its exposure. The two report goldens are re-measured and differ only by the new section and three summary counters. `71c8d9a`


## 0.8.7 — in progress, not yet tagged

- The recorder now sets the project's own modules aside for the duration of the run and restores the host's afterwards. A module the host process had already imported would not be executed again, so the run would record nothing for it and the trace would report a watched file as unwatched; the gate caught that as a flaky state, which is the reason the states are tested in practice rather than documented. `0f6aeee`
- The Runtime Observability Proof Gate is held as one test file, `tests/test_v127_observability_gate.py` (9): a real recorded event with its mechanism and source named, the tree it was recorded against, coverage limits proven by the run itself, and all four states exercised in practice, with a guard that VB6 is not claimed. Python passes; no other language is claimed. `eb18288`
### A real Python run can be recorded, and silence is never a negative observation (engine, approved change)
- `blackbox record --project <path> --out <trace> <script.py>` runs the script under the interpreter's line tracer and writes a `blackbox-trace/v2` document: events with file, line and function, the project's sha256, what the run watched, whether absence would have been recorded, and the limits. Standard library only. On a three-file project the recorded run puts `app.py:3` at `OBSERVED_EXECUTION`, `util.py:6` at `OBSERVED_NOT_EXECUTED` and `extra.py:1` at `INSUFFICIENT_COVERAGE`. `4891f58`
- The four states are what the model and the harness now use. A line-format trace can only say `OBSERVED_EXECUTION` or `NOT_OBSERVED`, and an incomplete coverage claim can never say `OBSERVED_NOT_EXECUTED`. The calibration harness leaves the two unscored states out of the arithmetic and counts them by state; on the synthetic corpus that moved 7 findings out of the score and replaced a false "under-predicts" reading with the fact that those lines were never watched. `4891f58`
- A trace that names the tree it was recorded against is verified against the analysed tree, and a mismatch stops the run rather than applying one project's evidence to another. `4891f58`
- `docs/INSTRUMENTATION.md` records what each language would need: Python proven; Java and Node needing a tool the repository does not ship; PHP, C# and .NET needing runtimes that are absent here; VB6, Classic ASP, Delphi, FoxPro, COBOL, Fortran and PL/SQL needing Windows or toolchains that are not present. VB6 has no approval because no experiment has been run. `4891f58`
- Tests: `tests/test_v126_runtime_recording.py` (8), including both guards that silence is never upgraded to a non-execution. `4891f58`

### One vocabulary, a calibration harness, and the relations held by tests (engine, approved change)
- The claim vocabulary lived in two modules with two wordings, and the export's `execution` said "observed to execute, in a trace supplied with the run" while the engine also uses `execution` for a path from the startup screen. `blackbox/claims.py` is now the single source for the three words the `claim` field may take, the four classes the model separates, and the meanings the export ships; the export and the advisory layer import it, and a test fails on drift. `20fc3e3`
- `blackbox/calibration.py` scores the estimates against a trace: scored and observed counts, base rate, Brier, Brier at the base rate, skill against it, a fixed-band table, and the sha256 of the project and the trace in the document. `blackbox calibrate <project> --trace <file>` and `--manifest` for a corpus. The document states that a trace is evidence of one run, and `corpus_kind` states whether the traces were recorded or written to exercise the harness. `20fc3e3`
- On the synthetic corpus in `tests/fixtures/calibration` the harness reports Brier 0.156927 against 0.178889 at the base rate, skill 0.123, with the 0.4-0.6 band tracking observation (0.5433 predicted, 0.5556 observed) and the 0.6-0.8 band under-predicting (0.6456 against 0.8889). That measures the harness, not the model: the probability model stays PARTIAL - NOT ACCEPTED, because no corpus of recorded runs exists. `20fc3e3`
- `tests/test_v124_invariants.py` holds the relations a future change must not break: vocabulary agreement between engine, report and export; `none` never carrying reachability and `execution` always carrying it; no execution probability from a graph path alone; a high or medium impact naming a proven entry; a screen that is affected never listed as reaching; an owner fact answered with a source or NOT PROVIDED; two runs byte-identical. `tests/test_v125_calibration.py` holds the harness arithmetic, determinism and hashed inputs. `20fc3e3`

### Owner facts are recorded per project, with their source or NOT PROVIDED (engine, approved change)
- The impact layer asked the six owner facts as prose with a None beside them: no record of an answer, no project it belonged to, no source, no date, and the third fact searched only inside the files the findings cite. There is now a catalogue of the six, a store keyed by a project identity that is a hash of its resolved path, and a rule that an answer needs a source and a non-empty value. A lookup never falls back to another project, and copying an answer across projects needs `--confirm` and records where it came from. `9a1ef6e`
- An unanswered fact is `NOT PROVIDED`, never a zero, an empty string or an estimate, and the page prints the question in full beside it. A provided answer prints its value, its class, its source and the date it was recorded. The questions that bundled two facts (cost and deadline, usage and effect) are now asked one at a time, so a report asks for 3 to 5 open facts per risk where it used to ask 2 to 3 questions. `9a1ef6e`
- The technical half of the table fact now searches the whole tree instead of the affected files only: on the conformance fixture it finds `Modules/modReports.bas` naming `SalesLines`, a file the old search could not see. The obligation half stays a question, because a name match in code is not an obligation outside it. `9a1ef6e`
- `blackbox facts record|list|forget|copy` and `--facts` on a run; a run reads the store only when it is named or already exists and prints which store it read and how many answers it found for the project. `docs/OWNER_FACTS.md` states the six facts, the rules and what the layer refuses to do. `9a1ef6e`
- Tests: `tests/test_v123_owner_facts.py` (12) holds missing-stays-missing, provenance, per-project isolation, the copy guard, technical versus regulatory, the whole-tree search and the page rendering NOT PROVIDED. The two report goldens are re-measured; the only change inside `risks` is the owner rows and the count of open questions. `9a1ef6e`

### The statement is read in its own language, and a screen no longer reaches itself (engine, approved change)
- The statement joiner ran on VB6 text only, so a finding in any other language was read from its cited line while the basis called that line a "statement", and the occurrence shape was empty for those languages. The joiner now has a rule per language, reads every analysed text, treats comments per language (an apostrophe is a comment in VB6 and a string in Python), and says "statement: not read" where it has no rule. On curated-arsenal that is 0 to 17 joined statements, and every one of the 58 findings' estimates moved because the evidence they rest on is now read: the total proposed score went 286.05 to 327.59 and confidence 0.59 to 0.71 on the rows where the statement had never been read. `3b36be8`
- Business impact counted a screen as reaching the affected files when the screen was one of them, because the walk seeded itself with its own start. On curated-arsenal R-001's proven line read "2 of 4 screens reach these files" and one of the two was `templates/index.html`, which is itself one of the risk's affected files. The walk now excludes its start, the path is printed with the claim, the excluded screen is named, and the startup screen being affected is its own fact instead of a path: R-001 now reads "screens that reach a file other than themselves: 1 of 4, templates/tool_detail.html reaches static/js/arsenal-client.js via templates/tool_detail.html -> static/js/arsenal-client.js", with `templates/index.html` named as excluded. The level stays medium on that one real path; the claim it used to rest on does not survive. `3b36be8`
- The two report goldens and the probability golden are re-measured, and each file says why: the only meaning that changed is a Classic ASP occurrence that now carries the shape its text always had, plus the impact wording above. `3b36be8`
- Tests: `tests/test_v121_statement_joining.py` holds the joiner per language (Python parentheses and backslash, a bracket inside a string, a `#` comment, the VB6 underscore, a language with no rule), the basis wording, and that a construct on a continuation line reads the whole statement; `tests/test_v122_impact_reach_evidence.py` holds that a screen that is itself affected is not counted, that a real path is printed, and that a risk in the startup screen is high and says which fact that is. `3b36be8`

## 0.8.6 — released

### The suite no longer depends on where it runs (tests, approved change)
- The report goldens recorded the fixture's absolute path, so the same code passed in one checkout and failed in another and a green run proved less than it looked like it did. The fixture root is replaced with `<PROJECT>` on both sides (`tests/golden_support.py`) and the two report goldens are re-recorded with it; the only other difference in them is the version string. `1c6e701`
- The ledger golden no longer pins `blackbox_version`. It failed on every version bump while saying nothing about the ledger, which is the same defect in a smaller place. `1c6e701`
- On this checkout the suite went from 11 failures to 2: `test_version_consistency` needs installed package metadata (`pip install -e .`) and `test_v113_phase0::test_write_sbom_refuses_a_document_the_validator_rejects` needs the optional `cyclonedx` extra. Both are missing dependencies in the environment, not defects in the code. `1c6e701`
### Configuration examples are read, and the files left alone are named (engine, approved change)
- `.env.example` and `*.json.example` are now identified by the format they are examples of and read as text, so the rules that look for credentials run on them. A `.env` file itself, which has no suffix and used to fall through to `Unknown`, is read the same way. On the arsenal scan this moves 2 of the 8 unanalysed files into analysis and leaves `LICENSE`, `.gitignore`, `.python-version` and `.gitkeep` unanalysed **by decision**: they hold no content any rule can act on, and they are listed with that reason rather than skipped in silence. `9c2c61b`
- An environment variable that qualifies the word it is named after - `AWS_ACCESS_KEY_ID`, `STRIPE_SECRET_KEY`, `GITHUB_TOKEN_VALUE` - now matches the credential key pattern. Before this the key stopped at the bare word, the `=` was never adjacent, and the most common way a credential is written in a `.env` file was invisible. `9c2c61b`
- Negative tests hold both sides: a credential placed in `.env.example` reaches the report and is redacted, and the four files deliberately left alone are still `Unknown` with `unsupported` maturity. `tests/test_v121_configuration_examples.py`. `9c2c61b`
### Routing and false positives (engine, approved change)
- A file is no longer skipped without saying so. `.f90`, `.f95`, `.f03`, `.for` and `.f` are Fortran and are listed as discovery-only; `.inc` is identified by what is inside it, PHP or a C/C++ header or Classic ASP, and stays `Unknown` with the reason recorded when it carries no marker. On the conformance fixture `db_config.inc` is now read as Classic ASP and its value reaches the report, `INVOICE.f90` is named Fortran instead of an unknown format, and the only unanalysed files left are three `.csv` data files, each with "no analyser is registered for this extension" beside it. `3260bb4`
- Coverage has three levels instead of two: analysed, discovery-only and not analysed. A file that was read and identified but that no rule analyses is no longer counted as analysed, so the percentage states what was read, not what was seen. On the conformance fixture that moved coverage from 68.8% to 75.0% with the Fortran file held out as discovery-only. `3260bb4`
- A file format is not a finding. `VERSION 5.00` says a file is a VB6 form and says nothing about what could go wrong, so formats are named on the file record and no longer raise compatibility findings. On the conformance fixture this removes the phantom risk with the evidence that created it: `R-001` was `high`, `likely`, confidence `0.86`, and its only evidence was `VERSION 5.00` at `vb6/InvoiceForm.frm:1`. The small fixture drops from 8 findings to 6 for the same reason. `3260bb4`
- A placeholder is not a credential. A value that says it is not real is reported as a sample configuration value at low severity, still located and still redacted, with an owner action that says no rotation is needed; only a value that is not a placeholder raises the hardcoded-credential risk. On the conformance fixture `F-0001` is now `low`, titled "Sample configuration value in source", at `asp_classic/db_config.inc:5`, and the credential risk is gone. `3260bb4`
- Negative tests hold the other side of each of those: an `.inc` with no marker stays `Unknown` with its reason, an unknown extension is counted and explained, a real-looking secret still raises the high credential risk, and a `.frm` and `.vbp` produce neither a finding nor a risk. `tests/test_v117_routing_and_placeholders.py`. `3260bb4`
- The coverage warning reads correctly for a single discovery-only file ("1 more file was read and identified but no rule analyses it") instead of using the plural form for one file. `e935204`
- Correction to the entry above: **four** existing tests changed in `3260bb4`, not three. They are `test_v085_compatibility.py::test_form_and_project_formats_are_findings`, which is now `..._are_not_findings`; `test_v092_roadmap.py` and `test_v093_owner_action.py`, whose fixture value `fake-fixture-credential` is a placeholder under the new rule and was replaced with a synthetic secret-like value; and `test_v107_trace.py::test_a_partial_trace_keeps_the_criterion_partial`, which needed a second claim-bearing file once the format finding no longer supplied one. The earlier text described four and said three. `564eb67`
- A credential used to reach the report through sections that quote the same line: the secret finding's own excerpt was redacted, but the compatibility finding, the probability contexts, the evidence index and the finding review printed the line as it was. Every analyser now reads redacted text, so redaction happens once, before anything is assembled, and no section can carry a value the finding hid. This was found by a test that asserts the value is absent from the whole report, not by reading the code. `564eb67`
- The sample-configuration risk now says what it means: "The detected value is a confirmed placeholder, not an exposed credential. The risk concerns future replacement with a real secret without appropriate protection." Severity `low`, confidence `1.0` (confidence in the assessment), likelihood `unlikely`, because in this product likelihood is whether the risk materialises and nothing shows a real secret replacing the value; `possible` claimed more than the evidence. Owner action: "Prevent storing real secrets in demo configuration files." `564eb67`
- `likelihood_basis` said the evidence had reduced a likelihood it had not reduced. It now separates the three cases: the evidence capped the rule's value, the rule stated less than the evidence allows, or the two agree. `564eb67`
- Every credential value used in tests is documented as synthetic in the test file, with two obvious placeholders and two secret-like values, and each case asserts the value never appears in the report while its location and `[REDACTED]` do. `564eb67`
### Three finding families (engine, approved change)
- SQL is now traced rather than matched on a line: the finding names where the value came from, the statement it was joined into, and the query call that consumes it. A bare `&` reports nothing, a parameterised statement reports nothing, and a static statement reports nothing. On the conformance fixture all three sites are detected with their paths: `asp_classic/sales_report.asp:8` from `Request.QueryString` at line 5, `foxpro/INVOICE.PRG:20` from `INPUTBOX` at line 19, and `vb6/InvoiceEngine.bas:16`, which returns a predicate built from its parameter and says the consuming query is outside the file. The old line-scoped rule and its title are gone; the two tests that asserted the old title now assert the new one. `8aa4289`
- Division by a value with no zero check, with the divisor and the searched line range in the claim. The conformance fixture reports the three unguarded sites (`asp_classic/sales_report.asp:15`, `delphi/InvoiceUnit.pas:14`, `vb6/InvoiceEngine.bas:11`) and reports neither guarded one (`foxpro/INVOICE.PRG:10` under `IF lnRevenue <> 0`, `cobol/INVOICE.CBL:19` under `IF WS-REVENUE NOT = ZERO`). A literal divisor and an output-only line report nothing. `8aa4289`
- Rounding applied before a further calculation, with the operation order in the evidence: `foxpro/INVOICE.PRG:6` rounded and consumed at line 8. The consequence says the later calculation used the rounded value rather than the exact one and does not assert a size for the difference. A rounded value that is only displayed reports nothing. `8aa4289`
- Every finding in these families carries its path as an evidence `trace` (role, line, excerpt) and a one-sentence `claim`; `docs/FINDING_FAMILIES.md` defines the families and what each refuses to report. `8aa4289`
### Memory: the writer builds what it writes, when it writes it
- The three derived sections (`finding_review`, `six_question_check`, `criteria_status`) are no longer built during the scan. A scan that does not need them says so (`include_review=False`), and `write_bundle` builds each one while it writes it, then drops it. `report.json` is written section by section with a streaming encoder, so no section is ever materialised as a string. A test compares the streamed document with the assembled one field by field and key order. `cf83901`
- Measured on 2,000 generated files: 41.2 s and 367 MB peak, against 47.0 s and 367 MB before. The remaining peak is the HTML page, not the report: analysis ends at 183 MB, `report.json` adds 11 MB, and the page adds 171 MB because it is still assembled as a single string. Splitting that template is the next change and is not in this commit. `cf83901`
- The HTML page is written one chunk at a time instead of being assembled as a single string, and the contents list is computed from the headings before writing, so the navigation the page needs is emitted in place. On the conformance fixture the page is byte-identical to the previous build apart from the generation timestamp, and structurally identical: 15 sections, 15 headings, 26 tables, 146 rows, 36 anchor links and 91,383 characters in both. Measured on 2,000 files: 42.2 s and 346 MB peak, against 41.2 s and 367 MB before. The remaining peak is the section pieces, which are still built before the page is written. `26d3c5b`
### The fixture as a gate
- The OldSupply fixture is now the regression gate for every engine change, in writing: `docs/REGRESSION_GATE.md`. It names what is enforced by tests (the fixture runs in full against the approved goldens; no secret reaches any artefact) and what a person must check (every added or removed finding explained with its file and line, nothing unproven turned into a claim, an intentional difference documented before it lands, and goldens re-taken only with the diff explained). `d9165f6`
- `tests/test_v120_regression_gate.py` holds the two machine-checkable parts: the fixture still matches `tests/golden/report_oldsupply.json` field by field, and a full bundle written from it carries no synthetic value in any file, not only in the finding's excerpt. `d9165f6`
- The gate is now written as the **BLACKBOX Regression & Evidence Integrity Policy** (`docs/REGRESSION_GATE.md`): a table with a verification method per row (full run, golden comparison, findings reviewed, whole-report secret scan, Evidence/Claim/Confidence, nothing unproven, documented differences), the acceptance rule that no engine change is accepted with an unexplained difference in the OldSupply results or a sensitive value in any section of the report, and the distinction that regression protection is not proof of correctness. `9c8f870`
- Evidence, Claim and Confidence became a test rather than a review step: every ranked finding carries an evidence id, a claim from the vocabulary, a confidence inside its bounds and its basis; every risk evidence item carries a file, a line and an excerpt; every path-traced risk carries its claim and a trace with a role, line and excerpt at each step. `9c8f870`
- The review table and the probability table are built inside the chunk that prints them, so neither is held while the rest of the page is assembled. The page is byte-identical to the previous build apart from the timestamp. Measured on generated projects: 300 files 2.5 s / 55 MB, 600 files 5.9 s / 89 MB, 1,000 files 12.7 s / 140 MB, 2,000 files 42.9 s / 293 MB. At 2,000 files that is 293 MB against 346 MB before this change and 367 MB before the writer work began. `ff9af9f`
### Severity and advisories (Phase 1)
- One severity vocabulary for the whole product: five bands with their meanings in writing, CVSS mapped through CVSS's own thresholds, and `unranked` stated as the absence of a severity rather than a low one. The engine's numeric weights are unchanged, and a test asserts every severity the engine emits is already in the vocabulary. `75d7030`
- Advisory mapping that runs offline against a dated snapshot, matches a package only when its name, ecosystem and version are known, reports a dependency with no package identity as unresolved instead of guessing one, and says plainly that a package with no advisory is not thereby safe. Every match carries the export's claim vocabulary and states that the version is affected, not that the vulnerable path is reachable. `75d7030`
### Export layer (Phase 0)
- The MCP surface is now driven by the official MCP Python SDK client over stdio: handshake, tool listing, three calls and a rejected write-named tool. A third-party client accepting the server is what this proves, not just my own transport test. `a783e88`
- The export has two modes: `compact` (default) references the occurrence table, `self-contained` embeds it so the document stands alone. A test resolves both and asserts they carry the same findings and the same contexts. `a783e88`
- Every SBOM is now checked against the published CycloneDX schema, offline, with the CycloneDX project's own validator before it is written, and a broken document is rejected by that same check. `3ebebc6`
- The MCP surface is tested through a real process over its real transport: the server is started, the protocol messages go in on stdin and the replies come back on stdout, covering initialize, the initialized notification, tools/list, listing, lookup, validation, an unknown tool and an unknown method. `3ebebc6`
- A versioned JSON export of a report, schema `blackbox.export/v1` at version 1.0.0, with the schema shipped in the repository and every exported document checked against it before it is written. Findings carry content-addressed ids (`BF-...`) beside the engine's own, so ids are stable across exports and across a reordering of the same results. `8354667`
- A read-only MCP surface over an export: eight tools that read findings, evidence, the call graph, the summary and the schema. There is no write tool and no command tool, and a test asserts the module cannot open a file for writing. `8354667`
- A CycloneDX 1.5 SBOM built from the dependency inventory the engine already produced, with the snapshot date and data source recorded and no package, version or licence invented. `8354667`
- `docs/EXPORT_SCHEMA.md` states what the layer does and, as importantly, what it does not do: it never re-scores, re-orders or adds a finding, and the report is byte-identical after an export, an SBOM and an MCP call. `8354667`
### Memory
- The report's content is now pinned by a golden taken from build `24bd07b` on two inputs, the small fixture and the multi-language conformance project: every section compared field by field, plus the whole document as one string. Any change to how the report is assembled has to keep it identical or fail. `74f4c1c`
- Each finding used to carry its own copy of the places its construct occurs, so a project of N findings with N occurrences produced N x N entries: at 1,000 files that was a 672 MB report holding the same information many times. The occurrences now live once in a table in the report, and a finding carries a reference to its entry plus the counts computed from it. On the same input, 1,000 files went from 1,213 MB peak and 54.2 s to 177 MB and 12.4 s, and the report from 672 MB to 71.7 MB. Nothing about a finding changes: `tests/test_v112_occurrence_equivalence.py` resolves every reference and compares the result with a stored copy of the report the previous build wrote, field by field. `489aad5`
- The report is no longer copied to be redacted, and `report.json` is streamed to the file instead of being built as one string and encoded again. On a 400-file project the same scan went from 996 MB peak to 246 MB and from 19.1 s to 10.0 s; 600 files went from being killed at 1,760 MB to finishing at 484 MB. `ab30c97`
### The demo service
- The demo page no longer promises 5,000 files. The limits it states are the ones it has been tested at (250 files, 2.4 MB uncompressed, 5 MB zip), an archive over either is refused before a scan starts with a message saying which limit it crossed, and the page says the numbers are tested rather than targets. 250 files finished; 300 was tested and was killed for lack of memory. `50cf479`
- The demo service that runs at the public demo is now in the repository, under `demo/`, imported unmodified from the running deployment (engine 0.8.5, build `8c8ef01f`) with its Dockerfile, requirements and tests. Before this it existed only as untracked files and a built image, so nothing about it could be reviewed or rolled back. `0e7c502`
- A small upload is shown in the unit it needs: a 411-byte zip reads "411 B" instead of "0.0 MB", and the exact byte count is one hover away. The same formatter prints the limits, so a row and the limits line can no longer disagree. `ad7cc2b`
- The job page follows the scan instead of reloading on a fixed 3-second timer: it asks the server for the job's state every 400 ms and shows the result the moment it is done. The job record is now written atomically, so a page load can no longer catch half a record and call a live job "not found", and a report that exists on disk is served even if the record has not caught up. `ad7cc2b`
- A job page now names the build that job was scanned with, instead of the build running when the page is opened. Jobs recorded before this change say "build not recorded" rather than claim a build they were not scanned by. `4b9faa0`

### Version and release hygiene
- The product version now comes from one place, so a report cannot print a version the code is not. `d2853f7`
- Version bumped to 0.8.5, and the stored ledger sample updated to match. `4a619c4`, `07bff4b`
- The earlier CipherLang export is kept under `archive/` so removing that repository did not remove the record. `47af4b8`

### What the report says about its own coverage
- The report states how many files it analysed, how many it did not, and why, instead of leaving a reader to assume the project was read in full. `c7d136f`
- A DB2 control card is no longer reported as Visual Basic 6. `c7d136f`
- The report states, per language, which compatibility rules were applied and which were not. `83094b4`
- The report no longer prints a version string from an earlier release. `7912a42`
- Output that said nothing about the code was removed rather than padded. `2ba48c9`

### Reading the system, not only its files
- The report reads the entry point, screens, controls, event handlers, tables and documents, so it describes the system rather than a file list. `4ba3ce3`
- VB6 project entries and module references are resolved, so the dependency graph connects real components. `ce7939d`

### Compatibility findings
- The compatibility rules cover the VB6 and COM patterns real VB6 code uses. `8a0936a`

### Risk register
- Every risk now carries impact and likelihood, not only a title. `43700bf`
- Every risk carries a priority band computed from stated factors, and one line saying which factors and values produced it. `807e233`, `e11be32`
- Every risk carries business impact and the facts only the owner can answer. `2ba6e87`
- The code behind each risk is printed with the risk, and every id resolves in the evidence index. `cdaae75`
- Findings, risks and work items now carry ids that connect to each other, and the chain is navigable inside the one report file. `5ce1545`, `2399270`, `4554113`
- A hardcoded secret is its own risk category. `86064f8`

### Credentials in reports
- Credentials found in source are removed from the report text and raised as a risk instead. `c6b21db`
- Redaction covers every pattern, every place the tool writes, and every artefact it writes. `2ef9ff8`
- Error text is redacted before it is stored, not when it is displayed. `3fd3028`
- Every secret finding tells the owner to rotate the value, and says that hiding it from the report does not protect the system. `8da5700`
- Redaction replaces only the value: an operator, a variable name or a keyword is never blanked, and a name that merely refers to a secret is not treated as one. `c6d3211`

### Priority and roadmap
- The report includes a ranked priority list, ordered by a stated method. `2f76e5c`
- The report includes a roadmap of phases and work items. `2a118c4`
- The ranked list now prints one row per ranked finding, which is the collection the summary counts, and a second table ranks files by their worst finding. `2247c9d`

### Probability
- Every finding carries a probability estimate with its basis, its confidence and its proposed score, and no band moved because of it. `6f9c428`
- The four questions are kept apart: is the structure there, can it be reached, does it execute, how often. `6648f5c`
- The basis carries the evidence and where it is, and the reason says why the score moved. `1599de0`
- A statement is read across its lines, so one construct gets one estimate rather than one per line. `9c1b854`
- Reachability is reported as unproven, not as disproved, and the basis says what the map covers. `80f8566`
- Recurrence counts independent contexts (path, screen, procedure, construct shape) instead of counting copies. `131a393`, `97cd836`
- Confidence counts independent support, with no second subtraction for a missing fact. `39e3eae`
- One evidence node is evaluated once, and the weight table is documented. `aeacb5c`
- The report shows an evidence-node table with a counted-once column, and the model document states the node rule. `a3f26d2`
- Renaming a whole project leaves the confidence vector identical, and a test holds that. `e99e194`, `5c26d56`
- The probability table is laid out to fit a printed page. `8d93892`
- The table and its reasons name the two confidences apart, so a reader cannot take one for the other. `5865e6f`
- The table is built after the ids exist, so every current score it prints is that finding's real one. `34f1dab`
- A probability view no longer edits the view it was given, so one finding's estimate cannot move another's. `c8d02a8`
- The model itself is written down in `docs/PROBABILITY_MODEL.md`. `081f5fe`

### What the report claims about itself
- The four criteria and the six risk questions are defined in writing, so the report can be judged against a stated standard. `5f813e7`
- The report opens with a criterion-status block: each of the four criteria marked met, partial or not met, with the measured reason. `504efef`
- Every finding answers the six risk questions in a per-finding check, and says UNKNOWN where the analysis does not know. `504efef`, `6648f5c`
- Business impact is split into proven, inferred and unknown, in the report and in the JSON. `bcc1325`
- The report is one standalone HTML file. `6648f5c`
- Four risk rules were added to cover findings that previously answered UNKNOWN, and the report accepts a trace file so observed execution counts as evidence. `61795e9`
- The report records capability gaps: what it could not read, what it read instead, per-adapter limits, and which pipeline stages exist. `f382ca7`
- Every number in the summary now comes from the collection the report body prints, so a reader who trusts the summary and a reader who scrolls see the same counts. `b41e4e2`
- One secret is one finding however many places use it: the literal is the finding and the places that read it are attached as use sites. `b41e4e2`

### Documents added
- `docs/REMEDIATION_POLICY.md` — engines, scope and the approval record. `ff60e7b`
- `docs/BASELINE.md` — the locked 0.8.5 numbers and how each is measured. `0e09320`
- `docs/PROBABILITY_MODEL.md`, `docs/BUSINESS_IMPACT.md`, `docs/CAPABILITY_GAPS.md`. `081f5fe`, `bcc1325`, `f382ca7`
- `docs/REPORT_CONTRACT.md` — which collection each summary counter counts, and the one-value-one-finding rule. `b41e4e2`, `2247c9d`
- `/CHANGELOG.md` at the repository root — this file: one plain-language entry per change, with its commit. `48e5d4e`
