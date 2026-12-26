# The ten gates: where the product stands

One page, ten gates, and the distance to the goal stated in evidence rather than
in impression. Every state below is derived from a file in this repository or
from the acceptance criteria as the owner wrote them; nothing here is typed from
memory, and no gate is called closed because work happened near it.

The rule this page obeys, in the owner's words:

> A closed gate carries a numerator, a denominator, a tree and a commit. A gate
> missing any one of the four is written as partial, naming what is missing.

A reader who disagrees with a state can follow the path and the commit to the
thing that proves it. Where a gate has no source, this page says so instead of
filling the gap.

## Where the criteria come from

The ten gates and their exit conditions are the owner's, not this repository's.
They were written out in full in two messages, and a third message corrected
both:

| Message | Sent | What it holds |
| --- | --- | --- |
| `ingressevent-01MAQ1MDMBSES76FPNY9GKW6BP` | 25 Dec 2026, 18:48 | Gates 0 to 9, one product in three tiers, AI as a query layer and never a source of truth, the fixed limits, the first commercial output, and the dependency order |
| `ingressevent-01MAQ1Z30KQS6QW73HSGK6N17S` | 25 Dec 2026, 18:53 | The numbered acceptance criteria: `G0-001`, `CL-001` to `CL-014`, `G1-001` to `G1-010`, `G4-001` to `G4-011`, `PA-001` to `PA-012`, the ten-folder package and its hard-fail list |
| `ingressevent-01MAQ231WTSR2ZQ6RHYFK105Z2` | 25 Dec 2026, 18:56 | Four corrections that replace parts of the two above rather than adding to them: the manifest's four states are the engine's vocabulary and the six are a reporting rollup with tests `G1-R01` to `G1-R07`; the licence splits into `G0-L01` and `G0-L02`; the claims view carries four added fields and no state of its own; the 41 tests are developer-reported until CI runs on the merged tree |

Where the third message and the second disagree, the third governs. The fixed
limits from the first message are unchanged: code modification and pull requests
are out of scope, a runtime agent inside a client's application is out of scope,
behavioural equivalence is out of scope with imported descriptive test evidence
and a human judge in its place, and sovereignty is not to be said before gate 7.

## The page

| Gate | State | Evidence | What is missing |
| --- | --- | --- | --- |
| 0 — governance and claims | partial | `LICENSE` @ `e6b2e26`; `docs/CLAIMS-VIEW.md` @ `5612fe7`; `docs/CAPABILITY-BASELINE.md` @ `a8150b6` | `G0-L02` closed at `d60a61c` (`THIRD_PARTY-NOTICES.md`); what remains open is the legal review of the licence text and of the notice, and the claims view is written rather than generated |
| 1 — input contract and inventory | partial | `blackbox/input_manifest.py` @ `f5bdcb8`; `tests/test_input_contract_matrix.py` @ `f5bdcb8`; `docs/GATE1-ROLLUP.md` @ `02e965f`; `blackbox/gate1_rollup.py` @ `66b80e7`; `tests/test_gate1_rollup.py` @ `66b80e7`; `blackbox/scanner.py` @ `25f56a2`; `tests/test_v161_report_reads_rollup.py` @ `25f56a2` | the numbers are on fixture trees, not a corpus; CI has not run on the merged tree; `G1-009` and `G1-010` are declared gaps, not implementations |
| 2 — evidence core | open | none | no row has a measurement, a tree and a commit |
| 3 — language depth | open | none | no per-language resolution share measured before and after |
| 4 — Egyptian market legacy | partial | C# and PL/SQL slices: `docs/EXIT-PROOF-CSHARP.md`, `blackbox/callgraph_csharp.py` @ `a8150b6`; `docs/EXIT-PROOF-PLSQL.md` @ `1ee43fe`, `blackbox/callgraph_plsql.py` @ `1ee43fe` | nine of eleven slices have no exit proof; the discovery inventory exists (`docs/GATE4-DISCOVERY.md`) and the order it settled is not yet worked through |
| 5 — many systems | open | none | no portfolio model, no consolidated report |
| 6 — enterprise layer | open | none | no dashboard, RBAC, audit log or retention policy |
| 7 — government package | open | none | no offline installer, no telemetry-absence proof |
| 8 — update and handover | open | none | no candidate-rule review flow, no handover report |
| 9 — evidence query | open | none | no natural-language query over the evidence index |

Seven of the ten gates have no evidence at all. That is the honest distance: the
programme has built the input contract, part of the evidence core's vocabulary,
and one legacy slice, and it has written the governance documents that the first
two gates need in order to be judged.

## Gate 0 — governance and claims

Exit condition, from the programme message: *any sentence in a presentation has a
row that supports it, or it is deleted.*

| ID | Criterion | Source |
| --- | --- | --- |
| `G0-001` | The project's licence position is stated precisely: a proprietary definition, an author, a root licence text, and the commercial and redistribution terms | `01MAQ1Z30KQS6QW73HSGK6N17S` |
| `G0-L01` | BLACKBOX's own licence: a clear, approved text consistent with the project's metadata, covering the rights holder, permitted use, the client's rights, copying, modification and distribution limits, commercial limits, the position on third-party components, and a reference to commercial agreements | `01MAQ231WTSR2ZQ6RHYFK105Z2` |
| `G0-L02` | Third-party component licences: a complete inventory and a review of their obligations | `01MAQ231WTSR2ZQ6RHYFK105Z2` |

State: **partial**. `G0-L01`'s text exists at the repository root and states the
rights holder, the SPDX identifier, the permitted use, the client's rights, the
copying and distribution limits and the commercial position.

`G0-L02` is **closed** at `d60a61c`. `THIRD_PARTY-NOTICES.md` names 55 distributions
with the licence identifier each declares for itself, reproduces 57 licence texts
with the sha256 of each as the test recomputes it, and records what four checks
found about copied or vendored code, including the declaration of what those
checks cannot establish. `tests/test_v158_third_party_notices.py` (10) fails when a
declared dependency loses its row or a reproduced text stops hashing to what the
notice records. Its limits are stated in the document and are not closed by it:
`tomli` is imported by `blackbox/datafiles.py` and is not declared in
`pyproject.toml`; `flask` is imported by a test fixture and its licence is not
established; the two container base images and their OS packages are named without
digests; and provenance is not proven, because a check finds licence text, not
authorship.

The gate stays open on one thing, and it is not a documentation gap that code can
close: the owner and his legal review own whether the licence text is approved.

The claims half of the gate is written: `docs/CLAIMS-VIEW.md` holds the view's
rules and `docs/CAPABILITY-BASELINE.md` holds the rows the view reads. The view
carries four added fields (`claim_id`, `claim_text`, `delivery_path`,
`last_verified`) and no state, no denominator and no kill condition of its own,
which is what the correction requires. It is not generated from the register yet,
so a row can still drift from the claim that cites it.

## Gate 1 — input contract and inventory

Exit condition: *the report says exactly what it read, and every file has one
final state.*

The engine's vocabulary is the manifest's four states, and the six are a
reporting rollup over them. The criteria, as numbered:

| ID | Criterion | Where it is held |
| --- | --- | --- |
| `G1-001` | Every discovered file is recorded | `tests/test_input_contract_matrix.py` |
| `G1-002` | No file is counted twice | same fixture |
| `G1-003` | One final state per file | same fixture |
| `G1-004` | Every exclusion has a named reason | same fixture |
| `G1-005` | Unsupported files appear as their own count | same fixture |
| `G1-006` | No silent read failure | same fixture |
| `G1-007` | The report's totals match the manifest's | `tests/test_v161_report_reads_rollup.py` |
| `G1-008` | The same inputs and settings give the same inventory | same fixture |
| `G1-009` | Marker files are classified, or the gap is declared | declared gap |
| `G1-010` | `.gitattributes` is classified, or the gap is declared | declared gap |
| `G1-R01` | Conservation: the six sum to the denominator | `tests/test_gate1_rollup.py` |
| `G1-R02` | Exclusivity: one rollup set per file | same fixture |
| `G1-R03` | Exhaustiveness: no unclassified file | same fixture |
| `G1-R04` | Traceability: every classification resolves to its state and reason | same fixture |
| `G1-R05` | Determinism: the same inputs give the same classification | same fixture |
| `G1-R06` | No mutation: the rollup does not change the manifest | same fixture |
| `G1-R07` | An unknown reason never becomes an implicit success | same fixture |

State: **partial**. The numerator and denominator exist, on fixture trees: the
manifest's 41 tests and the rollup's 9 tests pass at this commit, and the map's
worked example closes at 5 of 5 files. What keeps the gate open is what the
owner's own evidence path requires: these are local greens on fixtures, not a
measurement on a named corpus, and CI has not run on the merged tree. `G1-009`
and `G1-010` are declared gaps, which the criteria allow, but a declared gap is
not a pass.

The last mile is wired. The report builds the manifest for a working tree and
renders the rollup, so the number it prints is the manifest's number and not a
second count (`tests/test_v161_report_reads_rollup.py`). A source that is not
the root of a working tree has no manifest; the report says which boundary it
used and keeps its directory walk, so `G1-007` is held on working trees and not
on every source the engine accepts.

Two boundaries the implementation made explicit, and which belong here because
they narrow the claim:

- `Counted Only` is narrower than it first reads. A file is counted as bytes only
  when its extension has a parser and its content is binary; an extension with no
  parser is refused as `no_parser` and lands in `Unsupported`.
- `eligible` is not `analysed`. The rollup fills `Analysed` only from an analysis
  run, and until one runs the eligible files are counted as pending, so no report
  can print an analysed number the manifest never produced.

## Gate 2 — the evidence core

Exit condition: *any result returns to its evidence, its refusal and its
denominator, and any comparison that cannot be compared is refused by name.*

State: **open**. Rows 3, 4, 5, 6, 7 and 25 are named in the programme, and none
carries a measurement with a tree and a commit. `docs/BASELINE_AND_DELTA.md`
describes the baseline and delta contract and `blackbox/delta.py` refuses
incomparable runs by name, but a contract and a refusal vocabulary are not a
measurement. No criteria were numbered for this gate beyond the exit sentence;
that is a finding, not a gap this page can fill.

One row now returns a result to its evidence, its refusal and its denominator:
evidence-case adjudication (`docs/EVIDENCE-CASES.md`, `b891b7d`). Every verdict
names its rule and its evidence split four ways, every refusal names what was
refused, and the counts are claims answered plus claims refused over claims offered.
It does not close the gate. The row has no corpus, so it carries no agreement number
and no tree to compare against, and one row on fixtures is not the gate's exit
condition. The state above is unchanged for that reason.

## Gate 3 — language depth

Exit condition: *an improvement measured against a denominator, not a promise of
complete coverage.*

State: **open**. `docs/LANGUAGE_COVERAGE.md` exists and the call layers are
measured per language, but the gate asks for a before-and-after on a declared
corpus per language, and no such pair of measurements is committed. Criteria
beyond the exit sentence are not recorded.

## Gate 4 — Egyptian market legacy

Exit condition, per slice: *a measurement on a corpus of the same technology, and
a named refusal for what was not read.*

| ID | Slice | State |
| --- | --- | --- |
| `G4-001` | C# / .NET | measured, exit proof written |
| `G4-002` | T-SQL | not started |
| `G4-003` | VB.NET | not started |
| `G4-004` | VB6 | not started |
| `G4-005` | Oracle Forms | not started |
| `G4-006` | Oracle PL/SQL | measured, exit proof written |
| `G4-007` | Delphi / Object Pascal | not started |
| `G4-008` | COBOL | not started |
| `G4-009` | Database analysis | not started |
| `G4-010` | C#/.NET to T-SQL | not started |
| `G4-011` | Oracle Forms to PL/SQL | not started |

State: **partial**, two slices of eleven. The C# call layer is measured on two
trees named with their commits: Newtonsoft.Json at `52fa3ae`, 951 files, 47,904
call sites, 12,959 resolved, 27.05 per cent; Polly at `2f2627d`, 803 files,
34,562 call sites, 4,750 resolved, 13.74 per cent. The PL/SQL call layer is
measured on two trees the same way: alexandria-plsql-utils at `ada4875`, 114
package files, 7,188 call sites, 1,368 resolved, 19.03 per cent; utPLSQL at
`11b81f1`, 190 package files, 6,727 call sites, 2,650 resolved, 39.39 per cent,
with 26 of those 190 files unparsed and named. Each share is over the calls in the
files that parsed; the unparsed files are a file count (111 of 114, 164 of 190) and
are not folded into it. Every unresolved call is counted
by reason, and the shares are published per tree rather than averaged, because a
share belongs to a tree. The PL/SQL figures carry one number the C# figures do
not: a subscript and a call are the same characters, so 1,504 and 276 of those
call sites are subscripts of declared variables, and the share excluding them is
24.07 and 41.08 per cent. Both figures are printed, and neither is substituted
for the other.

Each slice must be measured on eight levels — discovery, content, structure,
symbols, dependencies, relationships, unresolved elements, and reviewable
evidence — and no technology is announced as supported in the absolute. The C#
slice covers the call layer on those two trees; it does not claim the other
levels for C#, and it does not claim the .NET toolchain.

The discovery inventory of the target technologies, which the programme places
before the slices, is `docs/GATE4-DISCOVERY.md`: eleven slices, the grammar each
has or has not, its licence and its measured parse rate, in the order those four
produce. It is what put PL/SQL second, and it is what puts T-SQL third.

## Gate 5 — many systems

Exit condition: *a consolidated report whose denominator is the number of systems
actually read, with those refused named and their reasons given.*

State: **open**. The data model the programme names — organisation, system,
source, snapshot, run, evidence, gap, candidate rule and its review, decision —
has no implementation and no document. Criteria beyond the exit sentence are not
recorded.

## Gate 6 — the enterprise layer

Exit condition: *permission tests proving a reader cannot see a system they are
not authorised for, and every sensitive action in the audit log.*

State: **open**. No bilingual dashboard, role model, audit log, data
classification, retention policy, identity integration or PDF and HTML executive
report exists. Criteria beyond the exit sentence are not recorded.

## Gate 7 — the government package

Exit condition: *a complete installation in an isolated environment and a restore
from backup, with no external connection.*

State: **open**. No signed offline installer, no telemetry-absence test, no
rehearsed backup and restore, no component and licence list, no operations and
support guide. The programme's own limit applies until this gate closes: the word
sovereign is not to be said before gate 7.

## Gate 8 — update and handover

Exit condition: *an update decision documented with its evidence and its limits.*

State: **open**. No candidate business-rule review with human approval, no update
options compared, no handover committee report comparing two versions. Effort and
cost estimates may not enter before calibration on real pilot data; until then the
output is a scope with a denominator, not a number.

## Gate 9 — evidence query

Exit condition: *an answer without evidence is a test failure, not an incomplete
answer.*

State: **open**. No natural-language query over the evidence index, and no rule
enforced in code that binds an answer to a file, a line and a tree hash. Criteria
beyond the exit sentence are not recorded.

## What this page is not

It is not a second register. The capability rows live in
`docs/CAPABILITY-BASELINE.md`, the claim identifiers in `docs/CLAIMS-VIEW.md`,
and the file facts in the manifest. This page reads them and states a gate's
position; it does not hold a fact of its own, and if a row here disagrees with the
row it cites, the row it cites wins and this page is wrong.

The dependency order is the programme's and is not reordered by progress: gate 1
before 2, 2 before 5, 5 before 6, 7 before anything governmental, and 9 last. Gate
4's internal order is settled by the first real corpus, not by guesswork.
