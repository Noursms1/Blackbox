# Decisions, and the evidence each one rests on

Every change to the engine is a decision, and a decision without its evidence is
an opinion. This file records each one with what proves it and who owns it. The
changelog says what changed; this says why, and what would have to be true for the
decision to be wrong.

Status words: **accepted** (the owner decided), **open** (waiting on the owner),
**recorded** (a limitation that is known and deliberately not fixed).

| # | Decision | Evidence | Status |
| --- | --- | --- | --- |
| 1 | A file that cannot execute never takes the top of the priority list, and the code tier leads every sort key | `tests/test_v119_priority_code_first.py`; `71c8d9a` | accepted |
| 2 | A VB6 `.frm` keeps its exposure, because the code in its event handlers runs | `tests/test_v119_priority_code_first.py::test_a_vb6_form_carries_code_and_keeps_its_exposure`; `71c8d9a` | accepted |
| 3 | The import graph stays its own layer, and the call layer is added beside it rather than replacing it | `tests/test_v118_call_graph.py::test_the_two_layers_are_both_in_the_report_and_stay_separate`; `71c8d9a` | accepted |
| 4 | A call edge exists only where `ast` resolves it exactly; everything else is counted by reason | `tests/test_v118_call_graph.py`; `71c8d9a` | accepted |
| 5 | The statement is joined by the rule of its own language, and a line is called a line where no rule exists | `tests/test_v121_statement_joining.py`; `3b36be8` | accepted |
| 6 | A screen that is itself an affected file is not evidence that a screen reaches it, and the startup screen being affected is its own fact | `tests/test_v122_impact_reach_evidence.py`; `3b36be8` | accepted |
| 7 | Owner facts belong to one project, carry a source and a date, and are `NOT PROVIDED` when missing | `tests/test_v123_owner_facts.py`; `9a1ef6e` | accepted |
| 8 | The table fact is two facts: what the tree proves about a table, and what only an obligation outside the tree can answer | `tests/test_v123_owner_facts.py::test_the_table_fact_is_answered_by_the_tree_and_by_the_owner`; `9a1ef6e` | accepted |
| 9 | One claim vocabulary, shared by the engine, the report and the export, with a test that fails on drift | `tests/test_v124_invariants.py`; `20fc3e3` | accepted |
| 10 | Calibration is inside the acceptance bar, and a synthetic corpus cannot satisfy it | `tests/test_v125_calibration.py`; `docs/PROBABILITY_MODEL.md`; `20fc3e3` | accepted |
| 11 | A trace reports one of four states, and silence is never a negative observation | `tests/test_v126_runtime_recording.py`, `tests/test_v127_observability_gate.py`; `4891f58` | accepted |
| 12 | A trace that names the tree it was recorded against is verified against that tree, and a mismatch stops the run | `tests/test_v128_compare.py::test_a_trace_from_another_tree_stops_the_run`; `4891f58` | accepted |
| 13 | A movement in probability, claim, reachability or impact with no change in the evidence behind it fails the gate | `tests/test_v128_compare.py`; this commit | open (the tool is built; the owner has not ruled on the rule) |
| 14 | R-001 stays `MEDIUM` and is marked conditional until its commercial justification is established | `tests/test_v122_impact_reach_evidence.py::test_a_level_that_rests_on_unanswered_owner_facts_is_conditional`; artefact field `level_status` | accepted |
| 15 | The owner-facts JSON store has no locking, so two concurrent runs could overwrite each other's write | stated in `docs/OWNER_FACTS.md`; not fixed | recorded |

| 16 | A baseline is immutable, and its id is the digest of its body, so a baseline edited after it was taken is refused rather than compared | `tests/test_v151_baseline_delta.py::test_a_baseline_edited_after_it_was_taken_is_refused` | accepted (owner, 24 Dec 2026) |
| 17 | A delta groups by `identity_shape` and never by id; an id that moved because the number of copies changed is `identity_rebased`, not a fix | `tests/test_v151_baseline_delta.py::test_a_shape_already_in_the_baseline_under_another_id_is_identity_rebased` | accepted (owner, 24 Dec 2026) |
| 18 | An entry may say a finding is new or gone only when the evidence gate holds, and every way it can fail has its own label rather than a weaker verdict | `tests/test_v151_baseline_delta.py` (N1-N5, G1-G5) | accepted (owner, 24 Dec 2026) |
| 19 | A delta carries no vocabulary of fixed or resolved: presence is what it can establish | `tests/test_v151_baseline_delta.py::test_no_entry_uses_a_verdict_word` | accepted (owner, 24 Dec 2026) |
| 20 | A delta across two projects, or over a run that did not complete, is refused with exit code 4 rather than compared | `tests/test_v151_baseline_delta.py::test_a_delta_across_two_projects_is_refused`, `::test_a_run_that_did_not_complete_is_refused` | accepted (owner, 24 Dec 2026) |
| 21 | The analyser digest includes the rule and adapter sources, so a comment edited in a rule module reads as `analysis_changed`; the conservative direction is chosen on purpose | `tests/test_v151_baseline_delta.py::test_adding_a_rule_file_changes_the_analyser_digest` | accepted (owner, 24 Dec 2026) |
| 22 | The draft's refusal of a comparison across a moved tree root is replaced by the instability rule: identical tree digest and identical analyser with a different result is a defect in the analysis, not a change in the code | `tests/test_v151_baseline_delta.py::test_an_identical_tree_with_a_missing_shape_is_an_instability_not_a_fix`; `docs/BASELINE_AND_DELTA.md` | open (proposed while building, 24 Dec 2026; the owner has not ruled on it) |
| 23 | A file the collector cannot open is recorded as unreadable and the pass continues, instead of the pass ending | `tests/test_v151_baseline_delta.py::test_a_file_that_cannot_be_read_is_recorded_and_does_not_stop_the_run` | accepted (owner, 24 Dec 2026) |
| 27 | `tests/test_v152_language_coverage.py::test_javascript_and_typescript_are_read_from_a_parse_tree`; `5037ade` | accepted (the owner asked for it, 24 Dec) |
| 28 | `tests/test_v152_language_coverage.py::test_an_adapter_cannot_report_findings_under_a_second_name`, `::test_a_java_security_finding_reaches_the_report`; `5037ade` | accepted |
| 29 | `tests/test_v152_language_coverage.py::test_a_discovery_only_label_is_counted_and_named_outside_the_total`; `5037ade` | accepted |
| 30 | Java enters the call graph with three resolved shapes and every other call refused by name, and the baseline row moves in the same commit | `tests/test_v153_java_call_graph.py`; `docs/CAPABILITY-BASELINE.md` Ownership row; google/gson `e44a74a` (15.9% of 24,602 call sites) | accepted (the owner set Java first, 24 Dec) |
| 31 | PHP enters the call graph with four resolved shapes, the grammar declared beside the layer that imports it, and the baseline row moved in the same commit | `tests/test_v154_php_call_graph.py`; `docs/CAPABILITY-BASELINE.md` Ownership row; symfony/console `eb4702f` (23.9% of 24,767 call sites) | accepted (the owner set the order, 24 Dec: Java, then PHP) |
| 32 | The execution gate may spawn a process, and only from `blackbox/exec/runner.py`, because running a fixture inside a container is the gate's purpose; the analyser still never runs the tree it reads | `tests/test_v05_repo.py::test_t16_no_subprocess_outside_gitrunner` with its `ALLOWED_SUBPROCESS` set; `.github/workflows/exec-gate.yml` | accepted (the owner's P1 gate, 25 Dec 2026) |
| 33 | ECC results are advisory and the merge gate is the project's own checks: a pending readiness check is an integration constraint, a neutral benchmark is not applicable here, and a security-evidence pass is not evidence that an artifact exists | `docs/REGRESSION_GATE.md`, section "Checks that are advisory, not gates" | accepted (owner, 25 Dec 2026) |
| 34 | C# enters the call graph with five resolved shapes, its grammar declared beside the layer that imports it, and the baseline row moved in the same commit | `tests/test_v157_csharp_call_graph.py`; `docs/CAPABILITY-BASELINE.md` Ownership row; JamesNK/Newtonsoft.Json `52fa3ae` (27.05% of 47,904 call sites) and App-vNext/Polly `2f2627d` (13.74% of 34,562) | accepted (the owner set C# as the first language, 25 Dec 2026) |
| 35 | The C# call layer is judged by a hand-written contract before its share is published again, and the five questions that contract leaves open - receiver typing, overload identity, interface and virtual dispatch, the population of call sites, and whether a share may be published while the contract is red - are the owner's to settle | `docs/DESIGN-CSHARP-CALL-GRAPH.md`; `tests/test_v189_csharp_call_contract.py`; `tests/fixtures/csharp_contract/` | open (waiting on the owner, 27 Dec 2026) |

## What is not decided here

The probability model's acceptance, the calibration criterion, the owner facts
themselves, and any change to evidence or risk policy are the owner's. This file
records what was decided and what proves it; it does not decide anything.

| 34 | Every number in the report carries one of four provenance states, and a measurement is invalidated by a change in the tree, the engine or the config rather than by a date | `blackbox/provenance.py`; `docs/REPORT_PROVENANCE.md`; `tests/test_v189_provenance_contract.py`; `blackbox/schema/export-v2.json` | accepted (the owner set the contract, 25 Dec 2026: "`stale` must not collapse into `unverified`", and "`valid_until` stays for owner facts and external facts, not for measurements") |
