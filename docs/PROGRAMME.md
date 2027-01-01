# The programme: five sections, and what an item must carry

Status: written 25 December 2026 against master `034cdfe`, from the owner's
message `ingressevent-01MAQ9GH0NCNGMNZBAAKYFKPE1` (25 December 2026, 21:05).

This is the governing document for the work after it. It is not a wish list and
it is not a roadmap in dates. Every item below carries the four things the owner
required of it, its state is read from the tree at a named commit, and an item
that cannot show all four is written open with what is missing rather than moved
to a finished column.

`GATES.md` stays what it is: the state of the ten gates, each with its criteria,
its evidence and its commit. This file is the ordered programme, the acceptance
evidence of each item, and the refusal named when an item cannot be accepted. The
two are read together and neither replaces the other.

## 0. The constitution

Six rules bind every item below, in every section, in every edition. They are the
owner's, quoted, and each one is written here with what it forbids in this
repository.

> مفيش قدرة تتسمى جاهزة من غير بسط ومقام وشجرة وcommit ورفض مسمى وtest كان
> بيفشل قبلها.

**1. Nothing is called ready without six things: a numerator, a denominator, a
tree, a commit, a named refusal, and a test that failed before the change.**
Forbids: a capability named in a README bullet, a delivery message or a gate page
because the code exists. A number without its denominator is not a measurement, a
denominator without its tree is not a population, and a test that never failed
proves nothing about the change that made it pass.

> مفيش دمج وmaster أحمر. الـsuite وفحص الـchangelog وسطر الـREADME شرط دمج، مش
> إصلاح بعده.

**2. No merge on a red master.** The suite, the changelog check and the README
progress line are one merge condition, checked before the merge, not repaired
after it. Forbids: pushing a series and fixing the red in a follow-up; merging
with a known-failing test because it is unrelated; treating the three checks as
advisory.
Held today by `scripts/premerge.py`, which exits non-zero when any of the three
fails, and which is run by hand rather than by the server: the branch rule is not
enforced, and that gap is stated in `README.md`'s own progress log for `079ee9c`.

> UNKNOWN يفضل UNKNOWN. غياب الدليل ما يتحولش لصفر ولا لنجاح ولا لاحتمالية.

**3. UNKNOWN stays UNKNOWN.** An absence of evidence never becomes a zero, a
success, or a probability. Forbids: an unanswered owner fact scored as low risk, a
state nothing measured printed as `0`, a missing answer turned into an estimate.
Held today in the manifest and the rollup (a state nothing has measured is
`pending`, not zero, `blackbox/gate1_rollup.py` at `66b80e7`), and in
`docs/OWNER_FACTS.md` (an empty answer is refused, not stored).

> المحرك ما ينفذش كود مستورد وما يعدلش مصدر إلا بقرار مالك صريح منفصل. دي هوية
> المنتج مش قيد مؤقت.

**4. The engine executes no imported code and modifies no source, except on a
separate explicit owner decision.** This is the product's identity, not a
temporary constraint. Forbids: a feature that runs a customer's build, script or
binary as a convenience; a "fix" applied to a scanned tree; a write path to a
repository the engine analyses.
Held today: the engine is read-only on the subject, and the one contained-execution
row is bounded to synthetic workloads with its limits stated in
`docs/CAPABILITY-BASELINE.md`.

> مفيش telemetry ولا اتصال خارجي افتراضيًا في أي إصدار، والمؤسسي والحكومي بالذات.

**5. No telemetry and no outbound connection by default, in any edition, and
especially in the enterprise and government ones.** Forbids: a default-on
analytics call, a licence check that phones home, an update ping, a crash report
sent without an explicit act. The isolated government product turns this from a
policy into a test (section four, item 2).

> كل تسليم ييجي بـcommit وعدد tests قبل وبعد وحدود مكتوبة في الوثيقة مش في رسالة
> التسليم بس.

**6. Every delivery carries its commit, its test count before and after, and its
limits written in the document rather than only in the delivery message.** Forbids:
a limits paragraph that lives in a chat message; a delivery whose test count is
"the suite passes"; a document that describes a capability more widely than its row
allows.

## 1. How an item is written

Each item has five lines, and none of them is optional:

| Field | What it must hold |
| --- | --- |
| **Outcome** | What exists when the item is done, in the owner's terms |
| **Accepted by** | The evidence that accepts it: numerator, denominator, tree, commit, and the test. Where the owner set a number, his number is used and no other |
| **Named refusal** | The refusal the item must produce, by name, when it cannot answer - not a silent zero, not a crash |
| **Depends on** | What has to be true first, from the binding order in section 11 |
| **State at `034cdfe`** | Done, partial, in flight, not started, blocked or deferred, with the commit that shows it, or with what is missing |

`deferred` is one of the six state words and it is narrow on purpose. His definition,
verbatim: «مؤجل: بند مقبول في الخطة، غير نشط عمدا، وله شروط دخول مسجلة» - an item accepted
into the plan, deliberately not active, with its entry conditions recorded. It is not
`blocked`, because no external obstacle stands on it. It is not `not started` either,
because that word does not separate an item nobody has decided about from an item decided
and deferred behind a gate. Section 13 holds the deferred items and the rules they carry.

Two rules keep this honest:

- **An item with a missing field is open.** It is not "mostly done", and code
  written against it does not close it. The field that is missing is named.
- **No measure is invented here.** Where the owner named an outcome without a
  measure, the item says the measure is not defined and leaves it open; section 9
  collects those. A criterion written by an agent would be a promise the owner
  never made.

## 2. Where the tree stands at `034cdfe`

This is the section-one ledger, read from the tree and the log at `034cdfe`, not
from recollection. It was written against `8bca9d5` and re-read against `034cdfe`,
the tree it lands on: five rows changed, and each says which commit changed it. The
per-item states in the sections after it are read at the same tree, `034cdfe`, so the
ledger and the items cannot name two different trees. The sections carry the same
field set for every item.

| # | Item | State | Evidence at `034cdfe` | What is missing |
| --- | --- | --- | --- | --- |
| 1 | Gate 1 count narration | done | `README.md` reads "51 not analysed" and "46 not analysed", names the discovery-only bucket in both triples, and attributes the percentage rise to the denominator shrinking; `66a5584` | nothing; the sentence is the one the tree publishes |
| 2 | One gate count from `GATES.md` | done | `tests/test_v160_page_references.py` counts GATES.md's prose from its tables, and the README's own count from the same table; `5eed193`, `80920aa` | nothing; both counts are counted rather than typed |
| 3 | Generalised README line, and no hand-written line | done | `scripts/readme_line.py` takes the step, sha, proof and open limit (`079ee9c`); `scripts/premerge.py` fails any entry naming a series commit without all four parts (`8d68a63`) | nothing; a hand-written line now fails the gate, proved by planting one |
| 4 | `test_version_consistency` no longer an open red | done | named skip + inventory row at `079ee9c`; CI runs 3.11 and 3.12 | nothing; the second interpreter case is stated in `docs/SKIP_INVENTORY.md` |
| 5 | The occurrence named: one content, several locations | done | `occurrence_of` on the finding, `findings_distinct` and `finding_occurrences` in the summary, and a baseline holding one item per content at its first location with `items_at_a_second_location` printed beside the count; `66a5584`, `a68425b`, `f826929` | nothing; 1 item plus 2 second locations equals the 3 the old baseline held |
| 6 | D1 comparison purity | done | pruned directories recorded with the reason that stopped the walk, `content_not_read` when the snapshot cannot say what it pruned (`2c87d8b`, `ecc1b2c`), and `content_read` with `read_at`, `pruned_at_walk`, `pruned_at_read` and `same_tree`, refusing `content_changed_since_the_walk` (`dbdda10`, `d5d01e1`) | nothing in the comparison; an edit in place that keeps path and length is still invisible, which is stated in the specification |
| 7 | Directory mode as its own item | done | `blackbox/input_manifest.py` reads a source that is not the root of a working tree under `source_kind=directory`: every regular file with its sha256, declared exclusions only and no `.gitignore`, no tracked, ignored or deleted sets, the kind recorded beside the subject hash rather than inside it (the owner retired the in-hash guarantee on 26 December 2026: the hash defines the material, `source_kind` and `mode_source` carry the provenance), and a subdirectory of a working tree read the same way; `69aef41`, `4e0bbba` | nothing in the contract; a subtree reads every file on disk beneath it, an ignored directory included, which the manifest states in a warning |
| 8 | PL/SQL: pinned, isolated, gaps named | done | `1ee43fe`, `56d506e`, `44dedc0`, merge `5d0691a`, `8bca9d5` | nothing in the slice; the fork question stays with the owner |
| 9 | The three third-party gaps | done | `pyproject.toml` declares `tomli` where it is imported; `THIRD_PARTY-NOTICES.md` establishes flask's identifier from the distribution's own `License-Expression` with its text at T-59, and names both container base images by digest; `b1b04fd` | the Debian package sets inside those images are still not read, which the notice states |
| 10 | One platform sentence in three places | not started, and blocked | the repository description is still "Security scanner with external repo workspace" (checked 25 December 2026, 21:07 UTC) | a write path to repository settings, and the sentence in the capability register |

Nine of the ten are done at `034cdfe` and one is open, counted from the table
above rather than typed: `tests/test_v160_page_references.py` reads the ledger's state
column and compares it with this sentence, so the two cannot disagree. None of the
three is waiting on a patch that exists. Item 7 is the whole directory-mode contract;
item 9 is three third-party gaps that need a decision or a proof rather than code; and
item 10 needs a write path this agent does not have, because the repository
description is not something a commit can change. Item 4 is done as a named skip, and
the skip is only honest while CI runs the interpreter that makes it run, which it
does.

## 3. Section one: the current foundation

### 1. The gate 1 count narration

- **Outcome.** The measurement sentence in `README.md` says 51 files not analysed
  before and 46 after, out of 809 and 804, with the three discovery-only files
  named in both. The numbers are not typed: a test derives them from the rollup.
- **Accepted by.** The owner's numbers, exactly: 809 total, 758 analysed, 51 not
  analysed, 93.7 per cent; against 804, 758, 46, 94.3 per cent; and a test that
  fails when the sentence and `blackbox/gate1_rollup.py`'s output disagree. The
  shape of that test already exists for `GATES.md`'s prose counts in
  `tests/test_v160_page_references.py` at `d994690`.
- **Named refusal.** None exists yet. The refusal this item adds is a failing test
  when the printed number and the counted number differ; until it exists, a typed
  number is the defect.
- **Depends on.** Nothing. It is first because a wrong number under the gate that
  says what was read makes every number after it suspect.
- **State at `034cdfe`.** Partial. The sentence was corrected at `66a5584`: it now
  names the discovery-only bucket and prints 51 and 46 of 809 and 804, with the
  percentage rise stated as the denominator shrinking. What is still open is the
  test: the figures in the README are typed, `tests/test_v161_report_reads_rollup.py`
  holds the report's own counts against the collection and does not read the README
  sentence, so a README figure that drifts from the rollup is still unnoticed.

### 2. One gate count, produced from `GATES.md`

- **Outcome.** The number of gates, and the number with no evidence, come out of
  `GATES.md` automatically, and the README carries that number rather than its own.
- **Accepted by.** The owner's criterion: one number, produced from `GATES.md`. The
  prose in `GATES.md` is counted from its own tables at `d994690`, and since
  `5eed193` the README's sentence is read and compared with the same table, so the
  two cannot state different numbers.
- **Named refusal.** A number typed rather than counted fails a test. That refusal
  now covers `README.md` as well as `GATES.md`; what it does not cover is any other
  figure in the README, which is item 1's half.
- **Depends on.** Item 1: the same defect, one sentence apart.
- **State at `034cdfe`.** Done at `5eed193`. The README said six while `GATES.md`'s
  table showed seven, and that is fixed: `README.md` now states seven, and
  `tests/test_v160_page_references.py::test_the_readme_count_is_the_gates_count`
  reads the README's sentence and the gate page's table and fails when they differ,
  so the number cannot be typed back into drift. What it does not cover: the
  README's other figures, which item 1 names.

### 3. A README line tool for any step, and no hand-written line

- **Outcome.** Any progress line can be written by `scripts/readme_line.py`, and a
  line typed by hand is refused by a check rather than by discipline.
- **Accepted by.** A line the tool wrote for a step the tool did not know about,
  and a check that fails on a line the tool would not produce - demonstrated by
  breaking it once and watching it fail.
- **Named refusal.** The check's own non-zero exit. Today the only check is
  `scripts/premerge.py`'s `_readme_line`, and it asks that some line names a commit
  in the series; a hand-typed line that names a real commit passes it.
- **Depends on.** Nothing; it is the mechanism every later delivery's line uses.
- **State at `034cdfe`.** Partial: the tool is general (`079ee9c`, and its own
  docstring says the first version carried one step's sentence), the check is not.

### 4. `test_version_consistency` is not an open red

- **Outcome.** Either the environment is pinned at 3.11 or later, or the check
  says environment mismatch explicitly. A red that stays open is not allowed.
- **Accepted by.** The owner's either/or, and both halves are visible: `pyproject`
  requires `>=3.11`; CI runs 3.11 and 3.12 (`.github/workflows/tests.yml:15`); and
  below 3.11 the test skips with a sentence naming the interpreter, recorded in
  `docs/SKIP_INVENTORY.md` with its reason and its legitimacy.
- **Named refusal.** The skip's own text, and the inventory row that has to carry
  it. A skip that is not in the inventory is the failure mode this item closes.
- **Depends on.** Nothing.
- **State at `034cdfe`.** Done at `079ee9c`. What remains is the interpreter the
  suite is run under, which is an environment fact and is stated, not hidden.

### 5. The occurrence named: one finding, one content identity, several locations

- **Outcome.** A content that sits at two paths - a source, a byte-identical copy,
  and a symlink to it - is one finding with one identity and several locations, and
  the risk counts do not double.
- **Accepted by.** The owner's criterion. The measurable form: on a tree holding a
  source, a copy and a link, the finding count and the risk totals equal those of
  the source alone, and the extra locations are stated rather than dropped.
- **Named refusal.** None exists for this item yet. A count of items left at a
  second location is a limit, not a refusal; the refusal this item needs is the one
  that says a comparison would otherwise compare one content with itself.
- **Depends on.** Nothing, but it shares its rule with item 6: the same content
  identity is what makes a delta honest.
- **State at `034cdfe`.** Partial. The identity scheme exists (`identity_shape`,
  `identity_occurrences`, `docs/FINDING_IDENTITY.md`), and the baseline carries the
  count per item (`blackbox/baseline.py:74`). What does not exist: the report still
  reads a symlinked source under its own path (`blackbox/scanner.py:307-316`), so
  one content at two paths is two findings with different ids, and the baseline
  still holds one item per finding rather than one per content - its last change,
  `2c87d8b`, added the pruned-directory record, not content grouping. The patch
  that groups by content was reported finished on 25 December and is not on master.

### 6. D1: a comparison reads the tree twice and records both readings

- **Outcome.** The snapshot carries a content-hash inventory of what lies outside
  the analysed set, or the probe records the tree's identity and the time it read
  it. A comparison that reads the current tree without recording when is forbidden.
- **Accepted by.** The owner's two alternatives, either one. The measurable form:
  a tree that changes between the walk and the comparison refuses, and the refusal
  is named; a row that read the tree carries the two readings.
- **Named refusal.** `content_not_read` for a pruned directory the snapshot cannot
  read (`2c87d8b`), and `content_changed_since_the_walk` for a tree that changed
  between the two readings (`d5d01e1`).
- **Depends on.** Item 5, for the identity a delta groups by.
- **State at `034cdfe`.** Done. `blackbox/paths.py` records every pruned directory
  with the rule that stopped the walk, the baseline carries that list in its limits,
  and `blackbox/delta.py` reads the pruned directories for the content of a file it
  would call removed, refusing with `content_not_read` when the snapshot cannot say
  what it pruned (`2c87d8b`). The second half landed at `dbdda10` and `d5d01e1`:
  every row that read the tree carries `content_read` with `read_at`,
  `pruned_at_walk`, `pruned_at_read` and `same_tree`, and a tree that changed under
  the comparison is refused with `content_changed_since_the_walk` rather than used.
  The limit stays as the specification states it: an edit in place that keeps the
  path and the length is still invisible to the walk.

### 7. Directory mode, as its own item

- **Outcome.** A source that is not the root of a working tree is read under a
  second contract: `source_kind=directory`, recorded beside the subject hash and not
  inside it, declared exclusions only, no tracked, ignored or deleted files, and
  denominators that are never mixed with the working-tree source. The kind was inside
  the hash until 26 December 2026, when the owner retired that guarantee: one material
  read two ways is one subject with one hash, and the provenance travels in
  `source_kind` and `mode_source`. A comparison across the two kinds is still refused
  by name - `different_source_kind`, and `source_kind_missing` when a side records
  none at all.
- **The contract version.** The rules above are named by `input-manifest/2`, and the
  name is recorded rather than implied: the report carries it as `schema_version` in
  `input_contract`, read from the one constant in `blackbox/input_manifest.py`. It opens
  the preimage of all four digests, so a version that moves moves all four values, and a
  comparison refuses a record that carries none (`schema_version_missing`) or a different
  one (`different_schema_version`) instead of comparing across two definitions. What the
  version did not do while it stood at `input-manifest/1` is move when the definition
  moved: the mode rule and the source kind both changed what the hashes cover under the
  same string, which is the defect the bump closes.
- **Accepted by.** The owner's contract, and a report on a plain directory that
  states its own denominator and its own exclusions. No measure is set beyond that;
  the item's acceptance is the contract being met on a named tree.
- **Named refusal.** `unsupported_source_kind` exists today, with four reasons
  (`blackbox/input_manifest.py:222-246`): not a directory, a bare repository, a git
  directory, and a plain directory or subdirectory with no tracked, ignored or
  deleted files. The item replaces that refusal with a second contract and must
  name the new one; a mode that silently reuses the working-tree denominator is
  the failure it exists to prevent.
- **Depends on.** Item 2's inventory work, which it shares, and nothing else.
- **State at `034cdfe`.** Not started. The report keeps its old directory walk for
  such a source and labels the boundary `directory_walk` with the refusal beside it
  (`docs/GATE1-ROLLUP.md` section 8) - a second count, declared, not a mode.

### 8. PL/SQL: pinned by hash, isolated behind an adapter, gaps named

- **Outcome.** The grammar is a pinned dependency reached through one module, the
  slice's gaps are recorded by name, the fork is not owned, and the call-site
  denominator says it is over parsed files only.
- **Accepted by.** The owner's criterion, and it is met in the tree: the pin is
  `requirements-plsql.txt`, version `0.1.0` with a sha256 for each of the nine
  artifacts and a paragraph saying what the pin does not establish; the adapter is
  `blackbox/plsql_grammar.py`, the only module that imports the grammar, and
  `tests/test_v162_grammar_pin.py` (4) holds it; the measurement is two named trees
  at `ada4875` and `11b81f1`, and the shares (19.03 and 39.39 per cent) are over
  the calls in the files that parsed, with 3 of 114 and 26 of 190 files unparsed
  stated as a file rate (97.37 and 86.32 per cent) rather than folded in;
  `docs/EXIT-PROOF-PLSQL.md` carries the claim, the red-first run and the limits.
- **Named refusal.** Every unresolved call by its own reason, including the two
  PL/SQL writes itself - `variable_binding` for a subscript that looks like a call,
  `attribute_call` for a qualified name that may be a record member - and
  `unparsed` for a file the grammar cannot read.
- **Depends on.** Nothing. It is the second slice of eleven and it landed alone.
- **State at `034cdfe`.** Done: `1ee43fe` (call layer), `56d506e` (pin, adapter,
  share), `44dedc0` (the boundary reaches the whole tree), merge `5d0691a`,
  progress line `8bca9d5`. Open within it, and recorded as gaps rather than
  claimed: the grammar constructs the slice cannot read (`@dblink`,
  `LISTAGG(DISTINCT ...)`, `treat(x as y).m()`, `dbms_tf.table_t`,
  `PRAGMA INLINE`, `q'[...]'`, `NONEDITIONABLE`, `XMLELEMENT(NAME "ROW", ...)`),
  and the ownership question, which is the owner's and is section 10 below.

### 9. The three third-party gaps

- **Outcome.** `tomli` is declared where it is imported, `flask`'s licence is
  proven in the fixture or the fixture is replaced, and the container images and
  their OS packages are identified by hash.
- **Accepted by.** The owner's three, and `THIRD_PARTY-NOTICES.md`'s own rule that
  a declared dependency has a row and a text that hashes to what the notice
  records. Acceptance is a notice where no row is missing and no image is named
  without a digest.
- **Named refusal.** `tests/test_v158_third_party_notices.py` (10) fails when a
  declared dependency loses its row or a text stops hashing to what the notice
  records. It does not fail for an undeclared import, which is why `tomli` is
  still open.
- **Depends on.** Nothing; it is the last of the foundation items because it is
  the least likely to break a build and the most likely to be forgotten.
- **State at `034cdfe`.** Not started, and stated as open in the tree:
  `README.md:152-155` names all three - `tomli` imported by
  `blackbox/datafiles.py` and undeclared, `flask` imported by a test fixture with
  its licence unestablished, and the two container base images and their OS
  packages named but not identified.

### 10. One platform sentence, in three places

- **Outcome.** The repository description stops saying "Security scanner", and the
  description, the README and the capability register say the same sentence.
- **Accepted by.** The owner's criterion: one sentence, three places. The sentence
  that exists in the tree today is `README.md:3`, "BLACKBOX is a local-first legacy
  system intelligence and modernization engineering platform"; the description and
  the capability register do not carry it.
- **Named refusal.** None; this item is a statement, not a measurement. What it
  needs instead is the owner's word if he wants a different sentence, because the
  description is public.
- **Depends on.** A write path to repository settings. The connected GitHub surface
  reads the repository and cannot change its description, so the change is the
  owner's to make or to grant a token for.
- **State at `034cdfe`.** Not started, and blocked on that write path. Checked
  live on 25 December 2026: the description is still "Security scanner with
  external repo workspace".

## 4. Section two: the enterprise product

The acceptance gate for this whole section is quoted in section 8. These items are
its parts. None of them is started; the enterprise layer is gate 6 in `GATES.md`
and it is open with no evidence.

### 1. Multiple workspaces and systems

- **Outcome.** A project per system, with its boundary, its source, its languages
  and its owner, and a comparison between systems that never mixes denominators.
- **Accepted by.** The gate's measure: two real systems in separate workspaces, on
  one commit with green CI. Per-system measures beyond that are not defined.
- **Named refusal.** Not defined. The refusal this item must produce is one that
  refuses a comparison across two systems whose denominators differ, by name.
- **Depends on.** Section one, items 2 and 7: the inventory is what a system's
  denominator is.
- **State at `034cdfe`.** Not started.

### 2. Identity and permissions

- **Outcome.** Users and roles for read, run and administration, enterprise SSO,
  and every sensitive action bound to an identity.
- **Accepted by.** The gate's measure: working permissions on the two systems, on
  the same commit and green CI. The SSO provider is the owner's decision (section
  10); no provider is named here.
- **Named refusal.** Not defined. An action without an identity must be refused by
  name, not allowed as the default user.
- **Depends on.** Item 1.
- **State at `034cdfe`.** Not started.

### 3. An audit log that cannot be edited

- **Outcome.** Who ran what, on which tree by its hash, with which engine and rules
  version, and what came out.
- **Accepted by.** Not defined. The owner named the content of the record and did
  not name a measure of immutability; a tamper-evidence test is the obvious form
  and is not his words, so it is left open.
- **Named refusal.** Not defined. A run that cannot be attributed must be refused
  rather than logged with an empty actor.
- **Depends on.** Item 2, for the identity the record is bound to; and section one
  item 6, for the tree identity the record names.
- **State at `034cdfe`.** Not started.

### 4. Scheduled rescan, and a delta between any two runs

- **Outcome.** A rescan on a schedule, a delta between any two runs, and in every
  comparison a separation of target drift from tool and rule drift.
- **Accepted by.** The gate's measure: a rescan and a delta on the two systems. The
  separation itself has no measure yet.
- **Named refusal.** Partly exists: `blackbox/delta.py` refuses an incomparable run
  by name (`docs/BASELINE_AND_DELTA.md`). The refusal this item still owes is the one that says which
  side drifted - target, engine or rules - instead of reporting the difference as
  one number.
- **Depends on.** Item 1 and section one item 6.
- **State at `034cdfe`.** Not started at the product level; the engine's delta and
  baseline exist as a command and a contract (`docs/BASELINE_AND_DELTA.md`).

### 5. An evidence exploration surface

- **Outcome.** Search across findings, calls and gaps, every number resolving to
  its file and its evidence line, and UNKNOWN visible rather than hidden.
- **Accepted by.** The owner's criterion - every number resolves to its evidence -
  and no measure of coverage or speed.
- **Named refusal.** Not defined. A number whose evidence cannot be resolved must
  be refused or shown as unresolved, not printed plain.
- **Depends on.** Item 1, and the evidence core the engine already carries
  (`docs/EXPORT_SCHEMA.md`, `docs/REPORT_CONTRACT.md`).
- **State at `034cdfe`.** Not started. `docs/CLAIMS-VIEW.md` is a written view, not
  a surface.

### 6. Arabic and English reports, and four export formats

- **Outcome.** Report templates in Arabic and English, and JSON, CSV, HTML and
  SARIF exports with versioned schema contracts.
- **Accepted by.** Partly met: the four formats exist with a schema-checked export
  (`docs/EXPORT_SCHEMA.md`, `blackbox/export.py`). Arabic templates are the new
  half and have no measure.
- **Named refusal.** The schema check refuses a document that does not match its
  contract; that refusal exists for the export and not for the templates.
- **Depends on.** Section four item 6 for full RTL, which is the harder half of
  Arabic and is specified there.
- **State at `034cdfe`.** Partial on the engine side: four formats and a schema
  contract exist; no Arabic template exists.

### 7. A documented API, and Git provider integration without write access

- **Outcome.** An API for running and reading results, and Git provider
  integration that needs no write permission on the source.
- **Accepted by.** The owner's criterion - the engine needs no write access - which
  is also constitution rule 4. The API's contract has no measure yet.
- **Named refusal.** Not defined. A provider credential with write scope must be
  refused by name.
- **Depends on.** Item 2, for the identity that calls the API.
- **State at `034cdfe`.** Not started.

### 8. Data lifecycle

- **Outcome.** Retention, deletion and full export for a project, backup and
  tested restore, and an upgrade with a tested data migration.
- **Accepted by.** The gate's measure names one part: a tested restore. Retention,
  deletion and migration have no measure.
- **Named refusal.** Not defined. A deletion that cannot be completed must be
  refused by name rather than reported as done.
- **Depends on.** Item 1, because retention is per project.
- **State at `034cdfe`.** Not started.

### 9. Enterprise operation

- **Outcome.** A documented install on Windows, Linux and containers, settings and
  secrets outside the code, run logs, and a support bundle redacted of client code.
- **Accepted by.** The owner's list, and the gate's "on one commit and green CI".
  The redaction has no measure; "redacted of client code" needs a test that a known
  client string is absent from the bundle, which is the obvious form and is not his
  words.
- **Named refusal.** Not defined. A bundle that would carry source must refuse to
  build rather than be cleaned by hand.
- **Depends on.** Section four item 1, which is the offline half of the same
  installer work.
- **State at `034cdfe`.** Not started. The root `Dockerfile` builds the demo
  service, not an enterprise install.

### 10. Performance with a denominator

- **Outcome.** Time and memory on named trees with their sizes, declared limits for
  when a tree exceeds them, and a named refusal instead of a silent crash.
- **Accepted by.** The owner's criterion, and the engine already has the shape of
  it: `scripts/measure_scale.py` measures N files at M functions and records wall
  time and peak RSS with the corpus shape (`CHANGELOG.md`, the entry at `802efb4`). What is
  missing is the declared limit and the refusal at it.
- **Named refusal.** Not defined. The refusal must name the limit that was
  exceeded; today a large tree either finishes or fails on the runtime's terms.
- **Depends on.** Nothing in this section; it can land before the layer it serves.
- **State at `034cdfe`.** Partial: the measurement exists, the limit and the
  refusal do not.

## 5. Section three: language and technology slices

### 1. Eleven slices, each landing alone

- **Outcome.** Every slice lands on its own with its denominator, its named refusal
  and a corpus named by commit. C# and PL/SQL are the first two; the rest follow
  the owner's order, which is reserved (section 10).
- **Accepted by.** The owner's per-slice criterion, and `GATES.md`'s gate 4 exit
  condition is the same sentence: a measurement on a corpus of the same technology,
  and a named refusal for what was not read. A slice with an exit proof is done; a
  slice with a grammar and no measurement is not.
- **Named refusal.** Per slice, by reason, as `docs/EXIT-PROOF-CSHARP.md` and
  `docs/EXIT-PROOF-PLSQL.md` do.
- **Depends on.** Section one items 2 and 7 for the denominator each slice is
  measured over.
- **State at `034cdfe`.** Two of eleven, and the inventory of the other nine exists
  (`docs/GATE4-DISCOVERY.md`, `d994690`). The table is `GATES.md`'s gate 4, rows
  `G4-001` to `G4-011`.

### 2. Oracle Forms: the input contract first

- **Outcome.** An input contract for Oracle Forms before any parser, because there
  is no grammar and no measurement. No slice is called supported because its files
  were discovered.
- **Accepted by.** The owner's criterion: a contract, and a measurement, before the
  word supported. Neither exists.
- **Named refusal.** Not defined.
- **Depends on.** Item 1.
- **State at `034cdfe`.** Not started. `docs/GATE4-DISCOVERY.md` records the
  discovery only.

### 3. COBOL, VB6, VB.NET, T-SQL: from parse to calls and dependencies

- **Outcome.** Each of the four reaches a call layer and dependencies, with the
  same refusal-by-reason standard the C# and PL/SQL slices set.
- **Accepted by.** The same per-slice criterion: a corpus named by commit, a
  numerator, a denominator, a named refusal.
- **Named refusal.** Per slice, by reason.
- **Depends on.** Item 1, and each slice's grammar decision.
- **State at `034cdfe`.** Not started. `docs/GATE4-DISCOVERY.md` records which of
  them has a grammar and which does not.

### 4. Delphi: the owner decides before any code

- **Outcome.** Either an alternative grammar, or documented legal isolation, or the
  slice is closed and declared closed. No Delphi code lands before the owner's
  decision, because the grammar is AGPL-licensed.
- **Accepted by.** The owner's decision, recorded. There is no technical measure
  that settles it.
- **Named refusal.** Not applicable until the decision; a slice closed by decision
  is declared, not left silently unsupported.
- **Depends on.** Section 10, the reserved decision.
- **State at `034cdfe`.** Not started, and blocked on the decision.

### 5. Database analysis: the input contract first

- **Outcome.** An input contract for schemas, procedures, jobs and interfaces
  before the analysis, because database analysis is not a language and a grammar
  does not describe it.
- **Accepted by.** The owner's criterion: a contract first. None exists.
- **Named refusal.** Not defined.
- **Depends on.** Item 1 and section one item 7, whose contract is the closest
  thing the tree has to a non-working-tree source.
- **State at `034cdfe`.** Not started.

### 6. A JavaScript and TypeScript call layer, and a wider resolution where the refusals are largest

- **Outcome.** A call layer for JavaScript and TypeScript, and resolution widened
  in the existing languages in the order of the largest refusal, without any claim
  of organisational ownership.
- **Accepted by.** The per-slice criterion: a corpus named by commit, a numerator,
  a denominator, a named refusal. The order of widening is measured, not chosen:
  the refusal reasons and their counts are already published per tree in
  `docs/CAPABILITY-BASELINE.md`.
- **Named refusal.** Per reason, as the existing layers do.
- **Depends on.** Item 1.
- **State at `034cdfe`.** Not started for the call layer; the resolution figures
  that set the order exist for seven languages.

### 7. Dependency maps between systems

- **Outcome.** Databases, files, interfaces and scheduled jobs mapped between
  systems, with every edge carrying its evidence or UNKNOWN.
- **Accepted by.** The owner's criterion - evidence or UNKNOWN, per edge - and no
  measure of map completeness, which would need a tree and a denominator he has not
  named.
- **Named refusal.** UNKNOWN itself is the named state here, and constitution rule
  3 governs it: an edge with no evidence is UNKNOWN, never absent.
- **Depends on.** Section two item 1, because a map between systems needs systems.
- **State at `034cdfe`.** Not started.

## 6. Section four: the isolated government product

Built on the enterprise product, not beside it. Every item below is also an
enterprise item with a stronger constraint, and the gate in section 8 is the
measure of the whole.

### 1. An offline install and update package

- **Outcome.** One signed file carrying the hashes of its components; install,
  upgrade and rollback each tested in a disconnected environment.
- **Accepted by.** The gate's measure: install, run, update and rollback in a
  network-free environment. "Tested" means on a clean machine, from the package,
  with the record kept.
- **Named refusal.** Not defined. An unsigned or hash-mismatched component must be
  refused by name before anything is installed.
- **Depends on.** Section two item 9, whose install work this is the offline half
  of.
- **State at `034cdfe`.** Not started.

### 2. Proof that nothing connects

- **Outcome.** Tests that block the network and prove the full run still passes,
  and a list of everything that leaves the machine, empty by default.
- **Accepted by.** The gate's measure: proof of no connection. The proof is a run
  with the network blocked, not a code review, and the list is published with the
  build.
- **Named refusal.** Not defined. A run that would need the network must fail by
  name rather than hang or degrade quietly.
- **Depends on.** Item 1, and constitution rule 5.
- **State at `034cdfe`.** Not started. The contained-execution row states that host
  egress on the hosted runner is not proven, which is the honest limit of the
  current position and not this proof.

### 3. A licence with no server

- **Outcome.** Activation and validity checked locally; a licence failure is a
  named refusal, not a silent disablement of old reports.
- **Accepted by.** The owner's criterion: local check, named refusal. The failure
  mode he names - reports that already exist becoming unreadable - is the one the
  acceptance has to show does not happen.
- **Named refusal.** The licence failure itself, by name.
- **Depends on.** Item 1.
- **State at `034cdfe`.** Not started. The current licence is evaluation-only and
  carries no mechanism.

### 4. Supply chain

- **Outcome.** A complete SBOM, signed artifacts, a reproducible build or its
  differences documented, and a licence list with no component whose ownership is
  unsettled.
- **Accepted by.** The gate's measure: SBOM and signatures. `THIRD_PARTY-NOTICES.md`
  at `d60a61c` is the beginning of the licence list - 55 distributions with the
  identifier each declares, 57 licence texts with their hashes - and it is not an
  SBOM.
- **Named refusal.** Not defined. A component with no settled licence must refuse
  the build rather than appear in a list with a blank.
- **Depends on.** Section one item 9, which is the same list at the other end.
- **State at `034cdfe`.** Not started.

### 5. Data protection

- **Outcome.** Encryption at rest and in internal transit, key management, data
  classification, and documented secure deletion.
- **Accepted by.** The owner's list. No measure is set for any of the four, and the
  standard that would supply one is not named.
- **Named refusal.** Not defined.
- **Depends on.** Section two item 8.
- **State at `034cdfe`.** Not started.

### 6. Arabic, in full

- **Outcome.** RTL interface and reports, fixed terminology, and tested
  accessibility.
- **Accepted by.** The owner's criterion names "tested accessibility" without a
  standard; the standard is not named by him, so no accessibility measure is
  written here. The RTL and terminology halves have no measure either.
- **Named refusal.** Not defined.
- **Depends on.** Section two item 6, the report templates.
- **State at `034cdfe`.** Not started.

### 7. The procurement package

- **Outcome.** A security document, a threat model, a vulnerability disclosure
  policy, a support and patch cycle, and a guide to administering and running the
  product in isolation.
- **Accepted by.** The owner's list. No measure; these are documents, and their
  acceptance is that they exist and say what they claim.
- **Named refusal.** Not applicable.
- **Depends on.** Items 1 to 5, which are what the documents describe.
- **State at `034cdfe`.** Not started. `docs/ADVISORIES.md` exists and is not a
  disclosure policy.

### 8. No claim of certification, sovereignty or compliance without a certificate

- **Outcome.** No sentence claims certification, sovereignty or conformity to a
  standard except with a certificate or a written owner decision. The current
  licence itself forbids the claim.
- **Accepted by.** Constitution rule 3 and the licence text. This is a prohibition,
  and its measure is a check that the sentence does not exist.
- **Named refusal.** The claims view refuses a sentence without a row; that refusal
  exists as a document (`docs/CLAIMS-VIEW.md`) and is written rather than generated.
- **Depends on.** Nothing; it binds every other item.
- **State at `034cdfe`.** Partly held: `LICENSE` and `docs/CLAIMS-VIEW.md` state it,
  and `GATES.md` records that no sovereignty claim is to be made before gate 7.

## 7. Section five: public release

Last, because publication freezes promises. Every item here inherits the licence
decision, which is the owner's (section 10).

### 1. The licence decision before any publication

- **Outcome.** Either the product stays private for evaluation, or a public model
  is written with its limits. The current licence is evaluation-only.
- **Accepted by.** The owner's decision, recorded in `LICENSE` and in the
  repository's own statement of it.
- **Named refusal.** Not applicable; this is the decision every other public item
  depends on.
- **Depends on.** The owner, and nothing else.
- **State at `034cdfe`.** Open. `LICENSE` at `e6b2e26` declares
  `LicenseRef-Proprietary` with evaluation-only permitted use.

### 2. Numbered releases, changelog, hashes, and a declared policy

- **Outcome.** Releases numbered with a changelog, install files and hashes, and a
  declared release and deprecation policy.
- **Accepted by.** The owner's list. The repository already has tags to v0.8.6, a
  changelog with its own test, and a release table; the install files and the
  deprecation policy are missing.
- **Named refusal.** `tests/test_v110_changelog.py` refuses a product commit that
  the changelog does not name; that is the closest existing refusal.
- **Depends on.** Item 1.
- **State at `034cdfe`.** Partial: releases and the changelog exist, the install
  files and the deprecation policy do not.

### 3. Install for a stranger

- **Outcome.** A Windows installer, a Python package and Docker, each tested on a
  clean machine from zero.
- **Accepted by.** The gate's measure: a stranger installs, runs the example and
  produces a report without asking, on every declared install channel.
- **Named refusal.** Not defined.
- **Depends on.** Item 2 and section four item 1.
- **State at `034cdfe`.** Not started. `pyproject.toml` builds a package; nothing
  is tested on a clean machine.

### 4. Public documentation

- **Outcome.** A quick start, a complete example with its report, a settings
  reference, per-language limits, and a FAQ.
- **Accepted by.** The owner's list. Per-language limits exist in
  `docs/CAPABILITY-BASELINE.md` and `docs/LANGUAGE_COVERAGE.md`; the quick start,
  the worked example and the FAQ do not.
- **Named refusal.** Not applicable.
- **Depends on.** Item 3, so the quick start is true of a real install.
- **State at `034cdfe`.** Partial.

### 5. Public channels

- **Outcome.** Issue templates, a security and disclosure policy, and contribution
  rules if the model is open.
- **Accepted by.** The owner's list, and the licence decision for the last part.
- **Named refusal.** Not applicable.
- **Depends on.** Item 1.
- **State at `034cdfe`.** Not started.

### 6. No usage data by default, and consent shown before sending

- **Outcome.** No usage-data collection by default; any optional sending happens
  with explicit consent and its content shown before it is sent.
- **Accepted by.** Constitution rule 5, and a test that the default build sends
  nothing.
- **Named refusal.** Not defined; the refusal is that the sending does not exist.
- **Depends on.** Section four item 2, which is the same proof in the harder
  environment.
- **State at `034cdfe`.** Not started.

### 7. A product page that matches the register

- **Outcome.** One sentence matching the capability register, examples with their
  numbers and denominators, and no marketing number without its tree.
- **Accepted by.** The owner's criterion. The one sentence is the same sentence as
  section one item 10.
- **Named refusal.** The claims view's rule: a sentence without a supporting row is
  deleted.
- **Depends on.** Section one item 10.
- **State at `034cdfe`.** Not started.

## 8. The acceptance gates, quoted

The owner wrote one gate for each product. They are quoted, and each is followed by
what would have to exist for it to be met. No criterion is added to them.

> مؤسسي: نظامان حقيقيان بمساحات منفصلة، صلاحيات وتدقيق شغالين، إعادة مسح
> وdelta، واستعادة نسخة احتياطية متجربة، وكلها على commit واحد وCI أخضر.

**Enterprise.** Two real systems in separate workspaces, working permissions and
audit, a rescan and a delta, and a tested backup restore, all on one commit with
green CI. For it to be met there has to exist: a workspace model with a project
per system; roles and SSO; an audit record bound to an identity and a tree hash; a
scheduler and a delta that separates target drift from tool and rule drift; a
restore that has been run; and one commit on which the suite, the changelog check
and the README line all pass.

> حكومي معزول: تثبيت وتشغيل وتحديث ورجوع في بيئة من غير شبكة، إثبات غياب
> اتصال، SBOM وتوقيعات، وتقرير عربي كامل من نفس التشغيل.

**Isolated government.** Install, run, update and roll back in an environment with
no network; proof that nothing connects; an SBOM and signatures; and a complete
Arabic report from that same run. For it to be met there has to exist: a signed
single-file package with component hashes; a network-blocked run that passes; a
published list of everything that would leave the machine, empty; a signed SBOM; and
a report whose every string is Arabic and whose numbers come from the run that
produced it.

> عام: مستخدم غريب يثبت ويشغل المثال ويطلع تقرير من غير ما يسأل، على كل قناة
> تثبيت معلنة، وبترخيص محسوم.

**Public.** A stranger installs, runs the example and produces a report without
asking, on every declared install channel, with a settled licence. For it to be met
there has to exist: a licence decision; three install channels each tested on a
clean machine; a worked example with its report; and documentation that answers the
questions the stranger would otherwise ask.

## 9. Measures the owner has not set

These items name an outcome and no measure. The measure is not defined, and this
document does not define one.

| Item | What is missing |
| --- | --- |
| Section two, 3 - the audit log cannot be edited | what "cannot be edited" is measured by: tamper evidence, append-only storage, or an external anchor. None is named |
| Section two, 5 - every number resolves to its evidence | no coverage measure: what share of printed numbers must resolve, and what happens to the rest |
| Section two, 6 - Arabic templates | no measure of template coverage, and no list of the templates required |
| Section two, 8 - retention and deletion | no retention periods, and no measure of a completed deletion |
| Section two, 9 - a bundle redacted of client code | no test of redaction is named |
| Section four, 5 - data protection | no standard for encryption, key management or secure deletion is named |
| Section four, 6 - tested accessibility | no accessibility standard is named, so "tested" has no test |
| Section four, 7 - the procurement package | no list of the documents' required contents beyond the five names |
| Section five, 4 - public documentation | no measure of completeness, and no required example |
| Section three, 7 - dependency maps | no denominator: which systems, which edge kinds, and what share of edges must be evidenced |

Two of these are close to decisions the owner reserved (section 10): the
accessibility standard and any named government standard. Neither is invented here.

## 10. Decisions reserved to the owner

Each is a question, its alternatives, and the cost of each stated in evidence
rather than in time. None is decided by an agent, and no item that depends on one
starts before it.

**1. The public licence model.** The current licence is `LicenseRef-Proprietary`,
evaluation-only, with reports from a client's code owned by the client and the
software, rules, schemas, templates and method staying with the owner (`LICENSE`,
`e6b2e26`). Alternatives: keep it private for evaluation; or a public model written
with its limits. Evidence that bears on the choice: `docs/CAPABILITY-BASELINE.md`
already states what is proven and what is not, and the third-party notice at
`d60a61c` lists 55 distributions whose licences a public release would have to be
compatible with. Blocks: every item in section five.

**2. The fate of the Delphi slice.** The grammar is AGPL-licensed. Alternatives: an
alternative grammar; documented legal isolation; or closing the slice and declaring
it closed. Evidence: `docs/GATE4-DISCOVERY.md` records the grammar, its licence and
the tree it was tried on; no measurement of the slice exists, so the cost of closing
it is a slice of eleven rather than a measured loss. Blocks: section three item 4.

**3. Owning the grammar fork.** Alternatives: keep the pin and the adapter, or take
the fork. Evidence: `requirements-plsql.txt` states what the pin does not
establish - that pip resolved the artifact from the index - and the adapter
`blackbox/plsql_grammar.py` is the single place a change would land. Owning means
maintenance, releases and licence responsibility for a chain of title the grammar's
own wheel does not make clean; the trigger the tree records is a real client corpus
stopping on a gap, after a licence audit. Blocks: nothing today; it would change
section three item 1's shape for PL/SQL.

**4. SSO providers.** Not named by the owner. Evidence that bears on the choice:
section two item 2 requires an enterprise SSO and no provider is recorded anywhere
in the tree. Blocks: section two item 2, and the enterprise gate.

**5. Supported install targets.** The owner names Windows, Linux and containers for
the enterprise product, and a Windows installer, a Python package and Docker for the
public one. What is not named: which Windows versions, which Linux distributions,
and which container runtimes are supported, and what "supported" obliges. Blocks:
section two item 9, section four item 1, section five item 3.

**6. The order of the slices after the first two.** C# and PL/SQL are fixed as the
first two. The remaining nine are ordered by the owner. Evidence that bears on the
order, and not a decision: `docs/GATE4-DISCOVERY.md` records for each slice whether
a grammar exists and whether a measurement is possible, and `GATES.md`'s gate 4
table carries the eleven. Blocks: section three items 1 to 6.

**7. Any named government standard.** No standard is named. Evidence: the
constitution and section four item 8 forbid a claim of conformity without a
certificate or a written owner decision, and the current licence forbids the claim
outright. Blocks: section four items 5, 6 and 7, and the government gate.

## 11. The binding order

> الأساس الأول، وبعده المؤسسي، والمعزول يتبني على المؤسسي مش بالتوازي معاه، والعام
> آخر حاجة لأنه بيجمد وعود. أي بند يتقدم على اللي قبله يبقى ادعاء من غير مقام.

The foundation first, then the enterprise product, then the isolated product built
on the enterprise one rather than beside it, then the public release last because
it freezes promises. An item moved ahead of the one before it is a claim without a
denominator.

What that forbids, concretely:

- a government item started before the enterprise item it depends on, because the
  isolated product is the enterprise product with the network removed, not a second
  codebase;
- a public item started before the licence decision, because publication is the act
  that makes the licence binding on users;
- a section-two or section-three item counted as progress on section one: the
  foundation's items are the ones that decide whether a number anywhere else can be
  trusted.

The order does not forbid parallel work inside a section. It forbids closing an
item whose dependency is open.

## 12. What this document does not do

- It does not restate the ten gates or their criteria; `GATES.md` owns those, and
  where an item here touches a gate, the gate's own criteria govern.
- It does not close anything. No item here is marked done without a commit, and the
  ledger in section 2 states which of the ten section-one items are open at
  `034cdfe`, counted from its own state column rather than typed here. Every one of
  them is waiting on work that is not in the tree, not on a patch that exists.
- It does not set a date, an effort estimate, or an order of work within a section.
  The owner's order is a dependency order, and the evidence of progress is a commit,
  not a plan.
- It does not decide any of the seven reserved questions, and no item that depends on
  one of them is started before the answer is recorded.
- It does not measure anything itself. Every number in it is a number the tree
  records at a commit, or a number the owner wrote; where neither exists, the item
  says the measure is not defined.
- It carries no test of its own. A document that describes work is not a
  capability, so the first rule does not reach it; what would make it checkable is a
  machine-readable item list, and the owner has not asked for one.

## 13. Section six: deferred items

An item here is accepted into the programme and deliberately not active. Its state is
`deferred`, defined in section 1: not `blocked`, because no external obstacle stands on
it, and not `not started`, because that word does not separate an item nobody has decided
about from an item decided and deferred behind a gate. base/head drift is the first item
to carry the state, by the owner's ruling of 31 December 2026, and no other item takes it
without an explicit deferral decision from him - nothing is reclassified by this section.

### 1. Base/head drift

- **Outcome.** Two trees can be compared and the comparison says what moved between them,
  claim by claim, without inventing a change: the manifest of each tree (commit and tree
  hash, extractor versions, scope of the scan, files, symbols, edges, and the unknowns
  stated as unknown), a stable identity for a symbol and a file with move and rename as
  their own states, a diff separate from an impact map, an impact map with named depth and
  breadth bounds whose truncations are recorded in the output, and a transition verdict
  per claim: appeared, fixed, persisted, returned after a fix, or cannot be determined.
- **Accepted by.** Six fixtures, measured and not asserted: no change, an added call, a
  deleted guard, a rename, a file move, and an incomplete scope. The commercial claim does
  not change before this package passes - his condition, not a suggestion.
- **Named refusal.** `cannot_determine`, in three places: an ambiguous match between two
  trees is refused rather than guessed; a difference in extractor version or in scan scope
  between the two trees blocks the comparative verdict unless it is recorded and handled;
  and a bound that truncates the impact map is recorded in the output rather than reported
  as completeness.
- **Depends on.** The SARIF spike (one sitting, a reference and not a dependency) and the
  Arsenal schemas (a day or two, already open). Then a discovery phase that runs base/head
  for real and measures it, because the current weeks estimate is read from the shape of
  the work and not from a run.
- **State at `034cdfe`.** Deferred, by the owner's ruling of 31 December 2026.
- **Why deferred.** An item left open is the widest known gap with no owner and no gate,
  and that is against what this product is. Without a base there is no way to prove that a
  proposal introduced a problem, fixed one, or left it exactly as it was, and that is not
  a presentation feature but the limit of the judgement claim. So the gap is named, owned
  by this item, and gated rather than carried as an open hole.
- **Entry conditions.** The contract and the fixtures first: the per-tree manifest, the
  stable identity, the diff separate from the impact map, and the six-fixture package. The
  comparative verdict stays blocked whenever the two trees were read by different
  extractor versions or over different scopes, unless that difference is recorded and
  handled. Nothing heavy starts before the SARIF spike and the Arsenal schemas are done,
  and before a discovery phase has run base/head for real and measured it.
- **Predecessors.** None recorded: the SARIF spike and the Arsenal schemas are the two the
  owner named as the work that comes before it, and both are open elsewhere in the
  programme rather than items this one blocks on by number.
- **Claim while deferred.** The commercial claim stays as it is, single-tree analysis. It
  moves only when the six fixtures pass, measured. A gate row in `GATES.md` is written
  when implementation actually starts and the comparison claim becomes part of a delivery
  or a sale; until then the gate is the entry conditions above, and the state is what is
  checked mechanically.

#### His words on deferring it

```text
تدخل خطة Blackbox، بس كبند مخطط مؤجل، مش مهمة تنفيذ تبدأ دلوقتي.

تفضل «مفتوحة» معناها أوسع فجوة معروفة بلا مالك ولا بوابة دخول، وده ضد طبيعة Blackbox نفسه: من غير أساس للمقارنة، ما يقدرش يثبت إن اقتراحا أدخل مشكلة أو أصلحها أو خلاها زي ما هي. دي مش ميزة عرض، دي حدود ادعاء الحكم.

شكل دخولها الخطة:

- العقد والفيكستشرز الأول: مانيفست لكل شجرة فيه هاش الكوميت والشجرة، وإصدارات المستخرجات، ونطاق الفحص، والملفات والرموز والحواف، والمجهولات صريحة.
- المطابقة قبل الـdiff: هوية مستقرة للرمز والملف، والنقل وإعادة التسمية حالات مستقلة. المطابقة الملتبسة تطلع cannot_determine، ما تتخمنش.
- الـdiff منفصل عن الأثر: الأول إيه اتضاف واتشال واتغير واتنقل، وبعده خريطة أثر بحدود عمق واتساع مسماة، وأي قطع بسبب الحد يتسجل في الناتج.
- حكم الانتقال لكل ادعاء: ظهر، اتصلح، استمر، رجع بعد إصلاح، أو لا يمكن التحديد. اختلاف إصدار المستخرج أو نطاق الفحص بين الشجرتين يمنع الحكم المقارن ما لم يتسجل ويتعالج.
- القبول برقم مقاس: فيكستشرز للا تغيير، وإضافة استدعاء، وحذف حارس، وإعادة تسمية، ونقل ملف، ونطاق ناقص. الادعاء التجاري ما يتغيرش قبل ما الحزمة دي تعدي.

الترتيب: الـSARIF spike عصر واحد ويدي مرجعا سريعا، ومخططات Arsenal يوم أو يومين وشغلها مفتوح أصلا. دول قبل التنفيذ الثقيل. وبعدهم تبدأ مرحلة اكتشاف base/head بتشغيل فعلي وقياس، لأن تقدير الأسابيع الحالي من قراية الشكل، مش من تجربة.

وممنوعاتك قائمة زي ما هي: لا vendoring، لا IR بموديل، لا Node عند التسليم، لا MCP. اللي يتاخد فكرة الـdelta guard كمرجع، والتنفيذ عندنا بعقدنا واختباراتنا.

فالحالة المسجلة: base/head في الخطة، مؤجلة ببوابة، والادعاء الحالي يفضل تحليل شجرة واحدة لحد ما تتبني وتتقاس
```

#### His words on the state itself

```text
أضف حالة deferred، وما تضيفش صف في GATES.md.

السبب فرق نوع: deferred حالة بند في البرنامج، أما GATES.md فبوابات منتج ودليل بمعايير نجاح وفشل. base/head حاليا قرار تخطيط وتسلسل، مش بوابة إصدار. لو دخل صف بوابة دلوقتي، هنخلط «مش هنبدأه قبل شروط» بـ«المنتج ما يعديش إلا بكذا»، ودول مش نفس الحاجة.

تعريف الحالة يكون ضيقا:

مؤجل: بند مقبول في الخطة، غير نشط عمدا، وله شروط دخول مسجلة.
مش متعطل، لأن مفيش مانع خارجي واقف عليه.
ومش ما بدأش بس، لأن «ما بدأش» ما بتفرقش بين بند لسه ما اتقررش وبند اتقرر تأجيله ببوابة.

والاختبار ما يعدّش الحالة بس؛ يتحقق إن أي بند deferred له سبب تأجيل، وشروط دخول، وبنود سابقة لو موجودة، وحالة الادعاء أثناء التأجيل. ويدخل في مقام عدّ البرنامج كحالة مستقلة، فالمجموع تتصالح من غير ما يتحسب نشطا أو منجزا.

إعادة تصنيف البنود القديمة ما تحصلش تلقائيا؛ base/head هو أول بند ياخد الحالة، وأي بند تاني يحتاج قرار تأجيل صريح.

لما يبدأ تنفيذ base/head فعلا ويبقى ادعاء المقارنة جزءا من تسليم أو بيع، ساعتها يتعمل له صف بوابة في GATES.md بمعايير قياس. لحد وقتها، البوابة شروط دخول مكتوبة على البند المؤجل، والحالة هي اللي تتفحص آليا
```

## 14. The states, counted

Deferred is its own state in this denominator: it is counted neither active nor done, and
the total is the number of items in this document that carry a state line. The counts
below are read from the items themselves by
`tests/test_v160_page_references.py::test_the_programme_counts_every_state_including_deferred`,
so a state that changes without the table changing fails there. An item whose state line
is not one of the six words is counted in the last row rather than reclassified.

| State | Count |
| --- | --- |
| done | 4 |
| partial | 7 |
| not started | 28 |
| in flight | 0 |
| blocked | 0 |
| deferred | 1 |
| recorded in prose, not in the vocabulary | 3 |
| **total items with a state line** | **43** |
