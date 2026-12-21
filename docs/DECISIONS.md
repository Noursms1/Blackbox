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

## What is not decided here

The probability model's acceptance, the calibration criterion, the owner facts
themselves, and any change to evidence or risk policy are the owner's. This file
records what was decided and what proves it; it does not decide anything.
