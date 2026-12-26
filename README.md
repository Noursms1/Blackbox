# BLACKBOX

BLACKBOX is a local-first legacy system intelligence and modernization engineering platform.

**Where the product stands:** [`GATES.md`](GATES.md) states the ten gates, each with its
acceptance criteria, the evidence that supports its state, the commit that evidence is at,
and what is missing where it is partial. Seven of the ten have no evidence yet.

**What comes next:** [`docs/PROGRAMME.md`](docs/PROGRAMME.md) is the ordered programme
in the owner's five sections, each item carrying its acceptance evidence, the refusal
named when it cannot be accepted, what it depends on, and the state it is in at the
tree it was written against.

## Status: not complete

BLACKBOX is not a finished product and this README does not claim it is. Every
report it produces carries a criterion-status block that marks each of the six
criteria met, partial or not met, with the measured reason.

At engine v0.8.6 the likelihood criterion is **partial**: a path in the structure
is not evidence that the path is taken, and the analysis collects no trace and no
log, so a theoretical path never becomes an execution probability without
evidence. The version named here is the engine this file ships with, read from
`blackbox/__init__.py`; the criterion text is the one the report prints, and
`tests/test_v129_capability_baseline.py` fails when the two drift.
Business impact, priority and the justification for it are partial wherever a
finding sits outside every risk: those rows say UNKNOWN and give the reason.

## Current capabilities

- Safe, read-only project discovery
- Legacy technology detection
- File inventory, with every file's outcome stated rather than implied
- Dependency extraction, and a separate import graph layer
- A call layer for Python, Ruby, Go, Java and PHP, with every unresolved call
  counted by its reason
- Symbol extraction, including parser-backed symbols for the parsed languages
- Business-rule candidate extraction
- Compatibility signal detection
- Evidence-backed risk assessment, with an evidence index
- Capability gaps: what the engine could not read, and why
- A baseline and a delta between two runs, refusing a comparison that would not
  mean anything
- Technology-specific modernization planning
- JSON, CSV, HTML and SARIF output, and a schema-checked export

### With an execution trace

If you have a run log, an access log or a profiler trace, convert it to the
`blackbox-trace v1` format and pass it in:

    python -m blackbox "C:\Projects\LegacyERP" --out "C:\blackbox-output" --trace run.trace

A finding the trace records is then reported as `execution, observed in the
trace`; everything the trace does not mention keeps the claim its static evidence
supports. Without a trace nothing changes. The format and the refusal rules are
in `docs/PROBABILITY_MODEL.md`.

## What is proven, and what is not

`docs/CAPABILITY-BASELINE.md` records what BLACKBOX proves today, capability by
capability, with the limit of each one beside it. It is the baseline any later
claim is measured against, and `tests/test_v129_capability_baseline.py` fails
when a claim in it drifts beyond what is proven.

## Progress

Each line is a step that landed, the commit that carries it, what it made
certain, and what it still leaves open. A line is not a claim that the step is
finished.

- 2026-12-25 - Licence. `e6b2e26`. The repository declares `LicenseRef-Proprietary`
  in `pyproject.toml` and now carries the notice at the root that the declaration
  points at, exactly as the owner approved it: evaluation-only permitted use,
  reports from a client's code owned by the client while the software, rules,
  schemas, templates and method stay with the owner, government conditions in the
  agreement with no claim of sovereignty or certification, and Egypt with Cairo's
  courts as the governing law. Leaves open: the complete third-party notice the
  text referred to was outstanding when this landed and is `THIRD_PARTY-NOTICES.md`
  at `d60a61c`, so what the licence still leaves open is the legal review of both
  texts, not the notice itself.
- 2026-12-25 - C# call layer. `a8150b6`. The call layer reads C# through the
  `tree-sitter-c-sharp` parse tree and answers five call shapes, counting every
  call it cannot answer by its own reason. Measured on JamesNK/Newtonsoft.Json at
  `52fa3ae`: 12,959 of 47,904 call sites resolved (27.05%); on App-vNext/Polly at
  `2f2627d`: 4,750 of 34,562 (13.74%). Leaves open: ownership, a running-program
  call graph, BCL resolution, overload sets (940 and 1,180 collapsed), the fact
  that a parse is not a compile, and anything about behaviour. The share is a
  property of those two trees, not of C#.

- 2026-12-25 - Gate 4 discovery: eleven slices, a parse path or a stated gap.
  `c16f4bc`. For each of the eleven slices the owner registered,
  whether a parse path exists today, the grammar and its version, that grammar's
  licence read from its own bytes rather than its metadata, what it would take,
  and what a parse tree cannot give. Measured on public trees at named commits:
  C# 951 of 951 files with no error node on Newtonsoft.Json at `52fa3ae`, PL/SQL
  111 of 114 package files on alexandria-plsql-utils at `ada4875`, VB6 220 of
  257 on PhotoDemon at `f46e2ad`, VB.NET 91 of 145 on staxrip at `2283bfd`,
  COBOL 9 of 106 on the AWS CardDemo at `59cc6c2`, Delphi 169 of 257 on Inno
  Setup at `8da890e` under a grammar whose licence is AGPL-3.0, and T-SQL
  through sqlglot at 392 of 433 and 125 of 129 statements. Leaves open: Oracle
  Forms has no grammar and nothing was measured for it, Database Analysis is not
  a language and needs its input contract defined, both integration slices are
  blocked behind their sides, no measurement ran on Windows, and a clean parse
  is not evidence that a slice is understood.

### The C# series, commit by commit

The series that made C# measurable, and what each commit in it establishes. The
line above names the layer; these name the steps that put it there.

- `a8ff090` - the fixture, red before the layer exists. Six tests that cannot
  pass until the layer is written, so the layer's arrival is a change of state
  rather than a claim.
- `a8150b6` - the layer. Five call shapes answered, every other call counted by
  its own reason, and the grammar declared beside the module that imports it.
  Proves the shape of the answer on two real trees. Leaves open ownership, the
  running-program graph, BCL resolution, overload sets, and that a parse is not a
  compile.
- `5deaf2c` - the changelog entry naming `a8150b6`, because the repository's rule
  is that a product commit is named in the changelog and the check reads the sha
  the branch actually carries.
- `5af8e22` - the exit proof, naming the series, the refusals by reason on both
  trees, and the limits in its own words.
- `f9e3f69` - the merge with the licence, which landed first; the two Progress
  lines sit beside each other rather than one replacing the other.

### The gate 1 series, commit by commit

- `f5bdcb8` - the input contract: `blackbox/input_manifest.py`, a disposition and a
  final state per path, with the reason named whenever the state is not Analysed,
  and 41 tests. Proves the manifest says what was read and what was not.
- `02e965f` - the six-state rollup map: a projection over the manifest, declared
  rather than implied.
- `a727e8e` - the rollup fixture, red first: nine tests that fail as a collection
  error on the missing module.
- `66b80e7` - the rollup itself: the nine red become nine passed, an unknown
  (state, reason) raises instead of dropping a row, and mapped plus pending must
  equal the subject denominator.
- `5612fe7` - the claims view over the capability register, status derived from
  evidence rather than typed.
- `92cfa7e` - the root-only skip declared in `docs/SKIP_INVENTORY.md`, with the
  reason and the condition under which it stops skipping. The skip itself is
  unchanged; the inventory now names it, which is what the repository's guard asks.
- `605348c` - `GATES.md`, the ten gates with their state, criteria, evidence and
  the sha that evidence sits at.
- 2026-12-25 - Third-party notice. `d60a61c`. `THIRD_PARTY-NOTICES.md` names 55
  distributions with the licence identifier each declares for itself, reproduces 57
  licence texts with the sha256 of each, and records what a check of the tree found
  about copied or vendored code; `tests/test_v158_third_party_notices.py` (10) fails
  when a declared dependency loses its row, when a text no longer hashes to what the
  notice records, or when the declaration about vendored code stops being true of the
  tree. Leaves open: `tomli` is imported by `blackbox/datafiles.py` and is not declared;
  `flask` is imported by a test fixture and its licence is not established; the two
  container base images and their OS packages are named but not identified; and
  provenance is not proven, because the checks find licence text, not authorship.

- 2026-12-25 - Gate 1 last mile: the report reads the rollup. `25f56a2`. The report
  renders `blackbox/gate1_rollup.py` over the run's own outcomes instead of counting
  its inventory a second way, so coverage carries the six states, the per-file state
  and reason, the denominator and the identity of the tree read. Measured on this
  repository before and after: 809 total, 758 analysed, 51 not analysed, 93.7 per
  cent, against 804 total, 758 analysed, 46 not analysed, 94.3 per cent - and 3 of
  the not-analysed in each are counted and not analysed, the discovery-only bucket,
  so 758 + 51 and 758 + 46 are the totals. The five files that left are ignored egg-info paths the old walk
  counted and the tree's boundary does not contain, so the percentage rose because
  the denominator shrank, not because anything was fixed. A symlinked source is read
  under its own path and stays outside the six, and a finding at a second location of
  the same content is reported as an occurrence of the first rather than as a second
  finding, so `summary.findings_distinct` and `summary.finding_occurrences` add up to
  the rows. Leaves open: a plain directory, or a subdirectory of a working tree, has
  no manifest by design and is labelled a directory walk.

- 2026-12-25 - Baseline and delta: a move is not a removal. `ecc1b2c`. The walk now
  records every directory it did not enter, with the rule that stopped it, in the
  baseline's limits and its summary; and before a file is called removed, the delta
  reads the pruned directories for its content, refusing with `content_not_read`
  when the snapshot cannot say what it pruned. `scripts/measure_baseline_delta.py`
  reproduces the case and exits non-zero if a move and a deletion ever read the
  same. Leaves open: the list records that a directory was skipped, not what is in
  it, and the content check only separates a move from a deletion when the bytes
  are still in the tree.

- 2026-12-25 - A merge gate, not a remembered step. `079ee9c`. the suite, the changelog check and the README line are conditions a merge has to pass, checked by a command that exits non-zero, rather than steps performed after the push
  Leaves open: the gate is a command run by hand, not a branch rule the server enforces;
  a merge that skips it is still possible, and the protection is that it is now one
  command rather than three remembered ones.

- 2026-12-25 - Gate 4 slice two: Oracle PL/SQL. `090b8e8`. the PL/SQL call layer resolves 1,368 of 7,188 call sites (19.03 per cent) on alexandria-plsql-utils at ada4875 and 2,650 of 6,727 (39.39 per cent) on utPLSQL at 11b81f1, with both shares also printed excluding the 539 and 181 calls whose name the tree declares as a variable (24.07 and 41.08 per cent), every refusal counted by its reason, and the grammar pinned by version and hash behind blackbox/plsql_grammar.py, which is the only file in the tree that imports it
  Leaves open: the share is over package files only, so the 46 SQL*Plus scripts in the
  alexandria tree are a separate population and are not blended in (17 parse, 0 of 365
  call sites resolve); the grammar is a fork of a 2022 original with one release
  published 16 December, so owning it is undecided; and a parse is still not a compile.

- 2026-12-25 - The page count counted, and the gate checks the line's shape. `5eed193`. the README's gate count is compared with GATES.md's table by a test, and premerge refuses a progress line that names a commit without the step, the proof and the open limit
  Leaves open: the shape check proves the parts are present, not that they are true; a
  line can still be written with the tool and say something the code does not do, which
  only a reader catches.

- 2026-12-25 - The gate reads the line's parts. `8d68a63`. premerge splits the Progress section into entries and fails any entry that names a commit in the series without a date, the step, the sha, what it proves and what it leaves open, proven by planting a hand-written line and watching it refuse
  Leaves open: the check proves the parts are present, not that they are true; a line
  written with the tool can still claim something the code does not do, and only a
  reader catches that.

- 2026-12-25 - Baseline and delta: the comparison reads the tree twice, and says so. `6cadc51`. the walk records what each pruned directory held, the comparison recomputes it before reading, every row that read the tree carries read_at, pruned_at_walk, pruned_at_read and same_tree, and an area that changed between the two readings refuses with content_changed_since_the_walk instead of reporting a file as removed
  Leaves open: the detector compares paths and sizes, so an edit in place that keeps
  path and length is invisible - the moved-and-edited limit one step earlier; and the
  cause vocabulary is now enforced at the row rather than documented.

- 2026-12-25 - Gate 1: the counts close, and a copy is an occurrence. `66a5584`. files_not_analysed plus the discovery-only bucket is the total the README publishes (758 + 51 = 809, 758 + 46 = 804), a finding at a second location of the same content carries occurrence_of, the summary states findings_distinct and finding_occurrences, and a baseline holds one item per content at its first location with items_at_a_second_location printed beside the count (1 item plus 2 second locations equals the 3 the old baseline held)
  Leaves open: a baseline built from a report follows that report's occurrence_of, so a
  report that never marked occurrences gives a baseline with one item per location
  again; and the second location is a path, not a proof that the two files are the same
  content rather than the same bytes.

- 2026-12-25 - The programme document. `4b2f5ca`. every item in the owner's five sections carries its outcome, the evidence that accepts it, the named refusal and what it depends on, with section one read item by item from the tree at the commit it lands on rather than recalled - five states changed between writing and landing and each names the commit that changed it
  Leaves open: the open items of section one are the ones the ledger names - the
  directory-mode contract, the three third-party gaps (tomli undeclared,
  flask's licence unproven, the container images unnamed by hash), and the repository
  description, which needs a write path this agent does not have. The sections after one
  are mostly not started, and the two items among them that are partial say what the
  tree holds: the performance item has its measurement and no limit, and the slice item
  has C# and PL/SQL landed and nine slices without an exit proof.

- 2026-12-25 - the programme document's counts. `52e09ed`. the done-and-open sentence is counted from its ledger by a test that fails on the typed one, and the gate prints the number a reader can count beside the number it collected
  Leaves open: the licence section's sentences about a notice that now exists, and the
  absence sweep across the repository's prose.

- 2026-12-25 - licence names the third-party notice. `a4bd506`. LICENSE states, in both places, that THIRD_PARTY-NOTICES.md at the repository root is the complete third-party inventory and that its per-component entry governs, and tests/test_v163_license_names_the_notice.py fails if the document is absent, if LICENSE stops naming it, or if any of the four old absences returns, matched on whitespace-normalised text because the sentence wraps across a line break and a literal grep missed it
  Leaves open: the legal review of the licence text and of the notice, which no test can
  do; and the three third-party gaps the notice records - tomli undeclared, flask's
  licence not established, the container images named without digests.

- 2026-12-25 - the absence sweep. `055be98`. every statement of absence in LICENSE, README.md, GATES.md, THIRD_PARTY-NOTICES.md and docs/*.md was checked against the tree at 034cdfe: three were false and are corrected (the README's licence line, and in docs/PROGRAMME.md the per-item states that named a tree the ledger does not use and three items false of it), two README line citations were stale and are corrected, and tests/test_v160_page_references.py now holds every per-item state label to the ledger's heading and the heading to a commit
  Leaves open: the absence statements that are still true, which are left as they are
  and listed in the worker's report with their verdicts; the programme's item states are
  read at 034cdfe and go stale again the moment the tree moves.

- 2026-12-25 - the second pass of the absence sweep. `5ad3bcd`. docs/PROGRAMME.md item 2 no longer says the typed-number refusal stops at GATES.md, which has been false since 5eed193, and README.md's programme line no longer says section one has four open items while listing three, nor that everything after section one is unstarted when two of those items are partial
  Leaves open: the absence statements that are still true across the repository, which
  the report lists with their verdicts rather than changing.

- 2026-12-25 - the delta's record and its silence. `35a89c8`. a file no language analyser knows records what was read (read_as text, read_whole true) while its outcome stays not_analysed with a reason, every not-analysed file carries one so coverage.reasons is no longer empty, and an addition that produced no shape gets an entry - a file:<path> row, or a pruned:<path> row when the file went into a directory the walk does not enter - measured on JamesNK/Newtonsoft.Json at 52fa3ae with 1,176 files, 38 items, reasons unknown_language 178 and over_budget 1, one appeared for the ordinary addition and one unverified naming pruned:bin for the ignored-directory one
  Leaves open: the analyser digest covers the rule and adapter sources, so a change in
  the collector moves what a record says without moving the digest: a baseline taken
  before this and one taken after look like the same analyser, and comparing them is not
  the like-for-like the digest promises.

- 2026-12-25 - directory mode as its own contract. `69aef41`. a path outside any git working tree is read under source_kind=directory with its own denominators, no tracked/ignored/deleted sets, exclusions from declared rules only and no .gitignore consulted, the kind inside the subject hash for both contracts so a comparison across them is refused with different_source_kind (superseded 26 Dec 2026: the kind is recorded beside the hash now, not inside it - `3872b1a`), and a report on the named directory /tmp/blackbox-docs-source states boundary manifest, kind directory, head no_git, its subject hash, denominator 38 with 38 Analysed, exclusions [] and could_not_read []
  Leaves open: a subdirectory of a working tree is still refused, because its tracked
  and ignored state exists one level up and neither contract can read it without
  attributing the parent's state to the subtree; and the directory walk reads every file
  it can open, so a large vendored tree is read unless a declared rule excludes it.

- 2026-12-25 - a subdirectory under the directory contract. `4eddab9`. a source that is not the root of a working tree is read under the directory contract whether it sits outside any tree or inside one, so an ignored build directory inside the subtree is read in full and counted (denominator 2 on the fixture), with a warning naming the working tree whose tracked and ignored state was not read
  Leaves open: the other three refusals stand - not a directory, a bare repository, a
  git directory - and a subtree that holds a large ignored directory is read in full
  unless a declared rule excludes it.

- 2026-12-25 - the three third-party gaps. `b1b04fd`. tomli is declared in pyproject.toml where it is imported (tomli>=2.5.0 with a python_version marker, quoted in the notice), flask's identifier is established from the distribution's own License-Expression (BSD-3-Clause at 3.1.3) with its text reproduced at T-59 and the sha256 recomputed by the test, and both container base images are named by digest with Dockerfile pinning its own, so no row is missing and no image is named by a tag alone
  Leaves open: the Debian package sets inside those images are still not read, which the
  notice names as the remaining gap; and flask stays undeclared because the fixture that
  imports it is read as text and never executed.

- 2026-12-25 - the collector in the analyser digest. `f5e8488`. the digest now covers the ledger engine, the file-outcome record and the walk, so it moved where it had stood still across the series that changed 178 file records, and a real baseline stored at b2282c9 is refused by compare() with analyser_changed naming both digests instead of being compared
  Leaves open: every stored baseline taken before this change is invalidated, which is
  the cost accepted here rather than discovered later; a reader with an older baseline
  has to re-take it.

- 2026-12-25 - the notice and the ledger cannot drift. `318eece`. THIRD_PARTY-NOTICES.md names no tree sha and states the date and environment it was resolved in, with three tests recomputing what the sha used to pretend to: no 40-hex sha in the document, every row either declared, provided by an installed distribution, resolved inside a named extra, or saying it is not declared, and each row's source column checked against its distribution's own declaration at the row's version; and docs/PROGRAMME.md's ledger marks items 7 and 9 done with their evidence, so its derived sentence says nine done and one open
  Leaves open: a row for a distribution this interpreter does not hold and no extra
  names would still pass if it said it was not declared; and the ledger rows' commits
  are checked for existence and the file they name only from the next series.

- 2026-12-25 - the workspace layer, and adoption that moves no evidence. `7aef291`. migration 7 adds the container and alters nothing above it; adopting a project row, a baseline and an artefact leaves every pre-existing row and both baseline ids where they were, and the delta between two adopted baselines is unchanged entry for entry; 17 cases, four of them the assertions the item owes
  Leaves open: narrowing decision 20 so a system binding decides comparability, which is
  why a rename still produces a false refusal; SSO against rule 5; and every surface
  above this layer.

- 2026-12-25 - the ledger's done rows are checked, not remembered. `5c408a4`. every done row of docs/PROGRAMME.md's ledger must cite a commit, every cited commit must exist, and when the row names a file as its evidence at least one of its commits must touch that file, proved both ways on the real ledger - a swapped sha fails naming the files it does not touch, a nonexistent sha fails, and the unmodified ledger passes
  Leaves open: a row that is done and names no file is checked only for the commit
  existing; and the check reads the ledger in docs/PROGRAMME.md only, not the gate table
  in GATES.md.

- 2026-12-26 - the push route, written down. `4eb14e4`. docs/PUSH-ROUTE.md states how a fresh agent obtains write access to this repository - the vault entry name, the slug path the vault materialises it at, and the GIT_ASKPASS shim - with no credential value in it, and records what the credential is from reads only: a fine-grained token acting as the user Noursms1 with push on 20 repositories, and a narrow entry that holds no usable token or key
  Leaves open: the route in use is not repo-scoped, so it is broader than the one
  repository it is used for; and the narrow entry stays unusable until it holds a real
  deploy key or a repo-scoped token.

- 2026-12-26 - a claim checker. `b3d5f75`. scripts/check_claim.py answers a sha, a path at a sha, a line, a piece of text or a count against the tree and exits non-zero when the claim is not found, matching text on whitespace-normalised content unless asked to be literal - so the wrapped sentence that a grep missed is found - with 8 tests running it as a program and two real claims from LICENSE checked at the end
  Leaves open: it answers one claim at a time and does not read the documents for claims
  to check, so a false sentence still has to be noticed before it can be checked.

- 2026-12-26 - the push route, settled. `626894d`. docs/PUSH-ROUTE.md names the narrow vault entry as the route on the owner's own token page (Repository access: Only select repositories, Noursms1/Blackbox selected), records that the wide token is revoked - 93 bytes in its file, GET /user returns 401 Bad credentials - and states the read that establishes scope is a private-repository 404, not two public 200s, because the public list and the permissions block on a public repository report the user's access rather than the token's grant
  Leaves open: the selection is asserted from the token page rather than re-derived by a
  read, since proving a write would need a write; and a deploy key would remove the
  question entirely.

- 2026-12-26 - the approval record and the apply gate. `1733a8b`. blackbox/governance.py is the governance engine and migration 8 creates approvals append-only; require() answers presence, project, patch digest, base revision, decision and expiry in that order with a reason code per failure, and repo/apply.py refuses before writing anything when no row matches - proved by two tests that fail with DID NOT RAISE on the previous apply.py and pass now, with the source HEAD asserted unchanged after each refusal
  Leaves open: approved_by is an identity the caller supplies and there is no directory
  of governed identities yet, so the governed-source rule is enforced only negatively;
  Validate still compares one fingerprint rather than the product's own delta, and
  Rollback still re-verifies nothing.

- 2026-12-26 - validate. `e98723d`. the sandbox is re-analysed with baseline.from_tree on both sides and compared with delta.compare, so a validation is the product's own comparison rather than a second mechanism; a comparison the delta refuses - a different source kind, a changed analyser, an incomplete run, an item it cannot place - is recorded as refused with its reason and never as a pass, and apply refuses anything that is not fixed; the sandbox now copies a plain directory as a plain directory, so the two sides differ by the patch and not by the isolation
  Leaves open: Validate still does not run the project's tests, which the policy states
  as its limit; Propose still carries a patch alone, without the files, the dependents
  or the verification plan an approver needs.

- 2026-12-26 - propose. `0ed25f0`. a proposal carries the evidence an approver needs beside the patch - the files it touches, what the analysis says depends on them with the rows that name no file counted, the base commit and the input contract, and the verification plan including the fact that it does not run the project's tests - stored in proposals.evidence_json (migration 9, additive) and readable with evidence_for(); the evidence holds no secret and keeps the finding with its file
  Leaves open: a real line edit is still produced only for SEC-SECRET, every other
  reason code is a template with no code change, and the patch content is still not
  reviewed by this tool.

- 2026-12-26 - verify. `5113d3d`. a verification records the proposal it verified and the patch digest, so a real repo verify followed by a real repo apply finds its row and applies - before this, verify wrote a row with no proposal and apply looked rows up by proposal, so the pipeline could never run and the refusal told a caller who had run verify to run it; a verification of a different patch is refused rather than counted, and the refusal names the proposal, the patch digest and the command
  Leaves open: a proposal's own patch still cannot be applied to the source for
  SEC-SECRET, because the emitted before-side is redacted - that is the owner's decision
  and nothing in this change touches it.

- 2026-12-26 - verify. `6c5ec8a`. an unverified apply now gets one of two refusals - verification_not_linked naming the row that exists and the proposal it names instead, or the one naming the proposal and the patch digest that has no row - and the hand-written verification fixture refuses a fixed result, so every ready-apply test starts from a row verify_patch wrote and linked; audited every other linkage table and none has a helper as its only writer
  Leaves open: the apply tests still start from a hand-written proposal row, because the
  real proposer's patch cannot be applied for SEC-SECRET until the owner's intent
  contract lands.

- 2026-12-26 - apply. `c838acd`. an unverified apply now gets one of three refusals by name - verification_missing, verification_unlinked, verification_patch_mismatch - each with a test through the real path, and the helper that writes a verification row by hand is gone from the apply tests: the ready-apply seed produces its fixed row through verify_patch, and what is left is seed_verification_state, named for seeding a state the real path cannot produce, refusing fixed
  Leaves open: the apply tests still start from a hand-written proposal row, because the
  real proposer's patch cannot be applied for SEC-SECRET until the intent contract
  lands.

- 2026-12-26 - render. `e6892f1`. the replacement a remediation writes is a kind from a closed enum with no field for replacement text, rendered per language and context only where a fixture runs that language's parser over the edited file - four cells expressible, fourteen refused by name, eighteen in the matrix - so a Python secret becomes a quoted placeholder that still parses and a JavaScript one is refused at proposal time; a proposal records the renderer that wrote it and an apply of a SEC-SECRET proposal from an older renderer refuses proposal_predates_the_renderer; and the apply gates select a verification by proposal and patch digest rather than by recency, with a disagreement between two rows about one patch refused as verification_conflict
  Leaves open: env_reference and config_reference have no rendering yet, so asking for
  one is a refusal; five languages and YAML are frozen until a parser for each is
  available here; and the proposal's own patch still cannot be applied for SEC-SECRET,
  because the emitted before-side is redacted and the intent contract is not built.

- 2026-12-26 - selection. `755f636`. no recency read is left on the apply path: the dead verification read is deleted, governance.require selects an approval by project, patch digest and base and only then lets the newest decision on that identity supersede, propose reads its new row with last_insert_rowid instead of MAX(id), and the one ordering left returns every row rather than picking one
  Leaves open: the intent contract is not built, so a SEC-SECRET proposal still cannot
  be applied.

- 2026-12-26 - linkdigest. `5b341b4`. the digest that will link a verification to a proposal is an HMAC-SHA-256 keyed by a file beside the database and not in it, with the algorithm recorded beside every digest and legacy rows left on sha256 rather than re-keyed, and two proofs held by tests: the database file read as bytes contains none of the key's bytes, and a comparison with the key missing raises rather than returning true
  Leaves open: nothing calls it yet - verify, apply, propose and governance still
  compute a plain sha256, so the guessing oracle is still open on the current path and
  this does not close it; the proposal's replacement kind is not stored on the row
  either.

- 2026-12-26 - changelog. `cd16582`. the changelog entry for d49c4d7, the commit that corrected four bare cells from no_parser to no_rendering_keeps_the_value_type
  Leaves open: nothing product-facing; this commit only records the reason a reader is
  given for four cells that stay refused.

- 2026-12-26 - governance. `ac465f7`. governance.latest is deleted so removed means absent from the tree, and the no-recency rule is held by a source scan of the apply path that fails on a descending order, a MAX(id) or an ordered single-row read of a verification, approval or applied record - tested in both directions, including that the scan actually finds the queries it judges
  Leaves open: the stored replacement kind and the keyed digest are still not wired, so
  a SEC-SECRET proposal cannot be applied.

- 2026-12-26 - gate. `89bb290`. the merge gate's own exit status is what a push acts on: scripts/merge_gate.sh returns it and says do not push on a refusal, and the test runs it against a failing gate, a passing gate and through a pipe - the shape that let a red tree reach the remote on 26 December
  Leaves open: nothing; this closes the mechanism, and the incident stays recorded in
  the changelog.

- 2026-12-26 - intent. `f8f0772`. a proposal stores the replacement kind and the reference from the closed enum, and the link is an HMAC-SHA-256 digest computed by propose, verify, apply and governance with digest_alg beside every digest - legacy plain-sha256 rows refused by name at both verify and apply rather than accepted down a second path, an approval recorded under another algorithm refused, and a secret proposal with no kind refused instead of defaulted
  Leaves open: the patch a secret proposal emits still cannot be applied, so a
  propose-verify-apply run for SEC-SECRET is not green; the ordering refusal and the
  parser cells wait behind it.

- 2026-12-26 - guard. `5671b7b`. the no-recency scan joins adjacent string literals before judging, and on its first run it failed on a live ORDER BY id DESC LIMIT 1 in apply.py that the first version had missed - the query now takes the oldest such row, since it is named in a refusal and decides nothing
  Leaves open: the guard covers verifications, approvals and applied records in the
  apply path; it does not judge the ledger's own scans reads, which select a latest scan
  by design.

- 2026-12-26 - doc. `099273b`. the rendering document records that its first distribution was wrong and was corrected, with the corrected split over the same eighteen cells - four proved, six waiting on a parser, six bare-value type changes, two quoting-inside-a-value
  Leaves open: the six parser cells and the two quoting cells stay refused until a
  parser or a rendering proves them.

- 2026-12-26 - doc. `15441b1`. the corrected distribution recorded as a correction in docs/REMEDIATION-RENDERING.md
  Leaves open: the refused cells stay refused until a parser or a rendering proves them.

- 2026-12-26 - readme. `bde2e14`. the progress line for the corrected distribution, so the gate has a line for a commit in its range
  Leaves open: nothing product-facing.

- 2026-12-26 - governance. `094a117`. the digest algorithm is required at the one place a decision is recorded, so a call site cannot forget it into a legacy-shaped row, and scripts/merge_gate.sh --push is the only thing that pushes - the gate first, the push only on a pass, tested with a fake git that must not be reached when the gate refuses
  Leaves open: rotation and the Windows ACL are still not built.

- 2026-12-26 - doc. `e3e72aa`. docs/PUSH-ROUTE.md now records which credential each push used and which claim about it is unverified - the pre-00:20 wide entry, the sixteen commits from 2c8819d to 4509b35 on the narrow entry with the admin claim marked unverified, and no settings change at all
  Leaves open: whether the narrow entry carries administration is another agent's claim
  and is not yet pinned to a call and a response field.

- 2026-12-26 - doc. `2692cbe`. docs/PUSH-ROUTE.md now states the admin finding with its limit: the credential authenticates as an account holding admin on Noursms1/Blackbox per GET /repos permissions, the token's own scopes were not enumerated, no admin action was exercised, and the provable facts about the sixteen commits are the entry name, the identity, the reported permission and a successful push
  Leaves open: the token's own granted scope set is not enumerated, and the token value
  cannot be compared with the one that pushed the sixteen commits.

- 2026-12-26 - pipeline. `56119eb`. the link key has a contract: a rotation is recorded in the row as the key generation, so an old verification refuses digest_key_rotated at verify and at apply instead of reading as a changed patch; rotation retires the old key under its own name and never writes over a key; a platform that cannot set 0600 refuses by name. tests/test_v179 (7), five of them red before the change
  Leaves open: the key file mode is a POSIX property with a named refusal elsewhere and
  no ACL written; a retired key stays on disk and nothing claims it is unusable; the
  generation is a 32-bit fingerprint.

- 2026-12-26 - pipeline. `397af7c`. the row a refusal names is the oldest decision rather than the newest, so the message does not move when an unrelated later row arrives; the outcome was already decided by identity, and apply and governance now answer the same question the same way. tests/test_v174 (one more, red before the change)
  Leaves open: the approval supersession that remains is the document's own rule - a
  later decision on the same patch and base replaces the earlier one - and is not
  recency choosing between candidates.

- 2026-12-26 - pipeline. `00e1db4`. the behaviour fixture for selection by identity in the other direction: an older matching verification wins over a newer row about another patch, which carries the result that would refuse if recency chose it. Coverage of behaviour that exists, green against the tree, not a fix
  Leaves open: the refusal direction was already covered; this closes the pair B-9/4
  named, and the static scan is unchanged.

- 2026-12-26 - pipeline. `5c5dd1e`. the four quoted cells the parser ruling covers are measured rather than expected: JavaScript, Java, Go and PHP at the pinned grammar versions each parse a rendered placeholder with no error node, keep the value a string literal, change no byte outside the span, and carry no secret; and each grammar is asserted to be the version pyproject pins
  Leaves open: this proves parsing in this environment, not containment inside the
  attempt image, and the cells stay refused in render.py until each is flipped with the
  proof behind it.

- 2026-12-26 - pipeline. `fe02358`. the containment image's grammar pins are declared: exec/requirements-parsers.txt carries the engine's own versions, exec/Dockerfile installs them, and exec/IMAGE-MANIFEST.md states what a build must produce and what a builder must record, with the artifacts this environment resolved and their hashes
  Leaves open: the image is unbuilt and unverified - no SBOM entry exists for it, the
  recorded hashes are for CPython 3.10 x86_64 while the image is 3.11, and the four cell
  measurements were made outside the image.

- 2026-12-26 - doc. `b07895c`. docs/PUSH-ROUTE.md now says 54 commits from 2c8819d to 01dbcec went out on the narrow entry, last push 02:18:53, and names the reflog of origin/master as the only place a count like that should be read from instead of a snapshot in prose
  Leaves open: no revocation line is written because neither entry has been revoked at
  GitHub yet; that line lands when it is a fact.

- 2026-12-26 - doc. `10b6364`. docs/PUSH-ROUTE.md now states three route facts: Noursms1/Blackbox is readable anonymously so a successful git ls-remote proves nothing about a credential and the proof must be a read that fails without it (GET /user 200 with, 401 without), push scope can only be proven by a push; deleting a materialised file is not deleting the vault entry and neither revokes the token; /tmp does not survive a restart so a shim there is not durable evidence. The commit count now carries the commit it was taken at
  Leaves open: no revocation line, because neither entry has been revoked at GitHub yet.

- 2026-12-26 - doc. `290661f`. docs/PUSH-ROUTE.md records as an open question whether a vault entry materialises into every sandbox that can push or only the one that requested it, with what is known (the file path a shim reads, and two agents describing the same vault contents on the same night) and why it matters: a credential swap has to be proven from the sandbox that will push
  Leaves open: whether a new entry reaches the other agent's sandbox is untested; 'the
  entry exists' and 'the pushing sandbox has it' are two different facts until it is.

- 2026-12-26 - intent-only materialisation for a secret, and a defect the integration test found. `903695b`. propose, verify and apply for SEC-SECRET work end to end: the proposal stores the kind, the source identity and the key generation, the patch is built from the live file and fed to git apply on stdin, a changed file refuses stale_source with no nearby-line search, the detector runs again on the span, the edited file must parse, an approval names the materialised digest, a rotated key refuses digest_key_rotated rather than accusing an unchanged file of being stale, a failed apply restores the bytes and refuses if the tree does not hash back, and no artefact holds the value; the test also found that the tool's own placeholder REDACTED_SECRET was read as a secret, so a redaction could never verify as fixed; 12 tests in tests/test_v180_the_patch_is_materialised_from_the_live_file.py
  Leaves open: a proposal that records a patch path is still read from that file, so a
  hand-written patch keeps the path it had; env_reference and config_reference still
  have no rendering; the identity shares the patch's key generation and is voided by a
  rotation on purpose.

- 2026-12-26 - pipeline. `8c5b49d`. the four quoted cells in Java, JavaScript, Go and PHP are proved against render()'s own output - no error node, the value still a string literal, every byte outside the span identical, the secret absent - and the matrix is computed at 8 of 18 expressible with no_parser down by exactly the four that moved, leaving only the two YAML cells carrying it
  Leaves open: the six bare cells stay refused for the type, which a parser would not
  change; YAML is held back by the ruling's own condition and no tag-executing parser is
  used.

- 2026-12-26 - doc. `f47c88e`. docs/PUSH-ROUTE.md now records the revocation as fact: both old credentials dead and proven by two 401s against a 200 in the same run, both vault entries and their materialised files and shims deleted, the live entry named with its path and its fail-closed shim, and push scope proven by a push rather than a read
  Leaves open: the Arsenal credential is alive and untouched, and whether that line's
  pushes use it is its own agent's to confirm.

- 2026-12-26 - pipeline. `e3d34f6`. separation of duties is enforced in governance.require() with five named refusals including the legacy row refused as unprovable, applied_by and the CLI's --applied-by are required so the rule cannot be checked against a value nobody supplied, and every approval carries a nonce generated inside record() from the act rather than from a caller. tests/test_v183 (5)
  Leaves open: the receipt's ALREADY_APPLIED return is unreachable through the real path
  because an earlier already-applied check fires first, and the crash-point tests are
  not written.

- 2026-12-26 - doc. `48b8198`. docs/ROUTE-SCOPE.md carries a superseded banner that keeps its finding, points at the generated inventory in Noursms1/curated-arsenal at docs/ROUTE-SCOPE.md as the copy to read, and says a number here that disagrees with the generated one is the stale one
  Leaves open: the generated inventory is the Arsenal tree's to maintain; this copy is
  not updated and will drift.

- 2026-12-26 - The subject hash takes its mode from the commit. `6467557`. a chmod without a commit cannot move the hash, a committed mode does move it, and a directory inside no working tree records no mode at all
  Leaves open: a manifest still does not record which rule produced its hash, so a
  reader cannot tell a commit-derived mode from an absent one.

- 2026-12-26 - The manifest says where the hash's modes came from. `5acef6a`. mode_source is beside the subject hash and outside its preimage, git-tree, none and mixed each reached by a test, and the two builders read one subject the same way
  Leaves open: the two builders cannot produce the same subject hash while the source
  kind is in the preimage, and the goldens' subject hashes are unchanged by this commit (superseded 26 Dec 2026: the source kind left the preimage, so the two paths now share one hash - `3872b1a`).

- 2026-12-26 - The source kind is provenance, not material. `3872b1a`. one material read as a checkout and as a directory gives one subject hash, with the source kind recorded beside it, and the preimage holds only the schema, the algorithm and the files
  Leaves open: both goldens move their subject hash once, and the recorded modes for the
  docs and json files stay as they are.

- 2026-12-26 - The no-shared-hash guarantee is retired. `4915e6f`. two source kinds with equal material share one subject hash, their provenance stays recorded, and a comparison with no source kind on one side is refused as source_kind_missing
  Leaves open: the two goldens keep the subject hashes the previous change gave them,
  and the modes recorded for the docs and json files are still untouched.

- 2026-12-26 - input contract version. `310e07b`. the contract's version is recorded in the report as schema_version from the one constant and refused by the delta when a record carries none or another; the four digests move because the version seeds them, and no other field moves
  Leaves open: a stored baseline written under the earlier version is refused by name
  rather than compared, and an analyser or scope identity that survives a version change
  is a separate decision with its own digest definition, not taken here.
- 2026-12-26 - agent roster: ten roles, one gate, and guards. `b51724c`. the roster is a contract and a gate before any agent exists: entering needs a permission, a scope, the scope's own policy sentence and an input identity, and leaving checks numbers against the engine's facts, claims against their evidence, three-state verdicts with UNKNOWN visible, secrets absent, proposals carrying a kind rather than text, applies carrying a bound verification, and an external output carrying a stamp only this gate mints - 39 tests, including one that fails if a refusal the module can emit has no fixture, and three deliberate breaks (policy sentence, number check, secret scan) each caught
  Leaves open: no model, provider or agent is wired or deployed; the eighteen agents'
  names are not in this repository, so the distribution counts 18/8/3 are the owner's
  numbers rather than a measurement here; the framework's own OTEL seal is a separate
  guard on the sidecar's source; the number rule scans narrative, claim, verification
  and result text and not a plan's step numbers, which is an interpretation recorded in
  the page.

- 2026-12-26 - roster: the applier is not the proposer, and the record is a hash chain. `6fcc159`. four additions from his ruling: an applier is refused by name as proposer_is_the_applier when it proposed the same proposal, and proposer_not_recorded when the gate holds no stamped proposal to compare against, so an agent may be an executor and a proposer but may not apply itself; the record is a hash chain where each entry carries the previous digest and verify_record walks it, so an entry rewritten by reaching the store fails to verify as record_chain_broken at the entry that does not link; the incident recorder must be owned by an existing agent before the roster goes live and never by an executor, refused as recorder_is_the_executor and reported as incident_recorder_unowned until owned; the narrative writer waits for the provider decision, reported rather than filled - 45 test functions and a closed set of 32 refusals, with two deliberate breaks each caught
  Leaves open: the roster is still mechanics inside a Python process and an agent that
  writes code can go around it, which the page now says plainly: real isolation is
  process boundaries and credentials, not this module; the eighteen agents' names are
  still not in this repository; no model or provider is wired.

## Safety

BLACKBOX does not execute imported source code, scripts or binaries.

The current version does not modify source files.

## Installation

Windows PowerShell:

    py -3.11 -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e ".[dev]"

## Run

    blackbox "C:\Projects\LegacyERP" --out "C:\blackbox-output"

Alternative:

    python -m blackbox "C:\Projects\LegacyERP" --out "C:\blackbox-output"

## Test

    pytest

## Generated files

Written by `blackbox <path> --out <dir>` on a fixture, listed in the order the
run writes them:

- report.json
- report.html
- dependency_graph.json
- dependency_graph.mmd
- call_graph.json
- evidence_index.json
- capability_gaps.json
- capability_gaps.md
- files.csv
- dependencies.csv
- risks.csv

## Support maturity

A detected file is not proof of language support, so the report states what each
language gets, not whether it is "supported":

- **Read by a parser:** Python (`ast`), JavaScript and TypeScript, Ruby, Go, Java
  and PHP (tree-sitter grammars, declared in `pyproject.toml`). The report names
  the grammar that read each file, so a zero for a language is a statement about
  a parse tree and not about a regular expression.
- **Read by a rule pack:** the labels the detector writes, with regex rules and
  framework knowledge. This is pattern matching over text and the report says so.
- **Counted and not analysed:** a label with no analyser is counted and named
  apart, never folded into the analysed total.

The call layer is narrower than the parser layer: it builds edges for Python,
Ruby, Go, Java, PHP, C# and PL/SQL only, with its own resolution rule per language
and every refused call counted by reason. `docs/CAPABILITY-BASELINE.md` carries the current
numbers per language and `docs/LANGUAGE_COVERAGE.md` carries the plan and what
each phase deliberately leaves out. Behavioral equivalence testing does not exist
yet and nothing in this repository claims it.

## Progress log

Each line records a step as it landed: the date, the commit that carries it, what it
proves, and what it leaves open. A line does not say a step is finished.

- 2026-12-25 — input contract: `blackbox/input_manifest.py` and `tests/test_input_contract_matrix.py`. commit: f5bdcb8. proves: 41 tests green — the subject boundary is named and is not config; content identity and snapshot state are separate hashes; the four final states are a view over dispositions and sum to the subject denominator; the denominators are layers, so an ingestion refusal never sits inside the analysed ratio; every refusal is named; every git call goes through the repository's runner, so a global ignore or a hooks path on the machine cannot move a file out of the boundary. leaves open: classification by marker and by .gitattributes (named as gaps in the row); no analysis layer exists, so the manifest reports eligibility and never "analysed"; nothing is wired into the CLI yet.

- 2026-12-25 — gate 1 rollup map: `docs/GATE1-ROLLUP.md`. commit: 02e965f. proves: the six-state inventory equation is a mapping from the manifest's four final states, one source per state, with the arithmetic on a five-file tree and the five invariants the view must hold. leaves open: the rollup is not implemented; the two classifications are decided here and reversible by one word each.

- 2026-12-25 — gate 1 rollup fixture: `tests/test_gate1_rollup.py`. commit: a727e8e. proves: nine tests hold the rollup invariants before the code exists, and the recorded red run is a collection error on the absent module — sum to the subject denominator once a run completes, exclusivity, a reason for every non-Analysed file, an unmapped reason raising rather than dropping a row, pending visible before the analysis run, symlinks outside the six. leaves open: the rollup is not implemented in this commit; three of the nine were corrected while implementing it, and each correction is named in the implementation's line.

- 2026-12-25 — gate 1 rollup: `blackbox/gate1_rollup.py`. commit: 66b80e7. proves: the nine-test fixture goes from a collection error to 9 passed, and three deliberate breaks are each caught (binary mapped to Unsupported, eligible called Analysed without a run, an unmapped reason silently excluded). leaves open: the rollup is a projection with no renderer and no report wiring; the analysis-run vocabulary is the single value "analysed"; and three fixture corrections were needed while implementing — two tests asserted the equation closed with no analysis run, and binary_not_text is unreachable for a name whose extension has no parser, so Counted Only is narrower than the map first read. The mapping is unchanged; the boundary is now known.

- 2026-12-25 — claims view: `docs/CLAIMS-VIEW.md`. commit: 5612fe7. proves: a claim is a register row plus evidence, with four added columns (claim id, status, evidence, last verified) and status derived from evidence rather than typed, across six statuses. leaves open: the view is specified, not generated; claim ids beyond CL-014 are unassigned; INTERNAL_ONLY is to be filtered out of external documents, which no renderer implements yet.

- 2026-12-25 — skip inventory: `docs/SKIP_INVENTORY.md`. commit: 92cfa7e. proves: `tests/test_v156_skip_inventory.py` passes with the input contract's skip declared — a skip is named with what it depends on, whether that holds in CI, and one of the three classifications, so a root-only guard is visible rather than a gap. leaves open: nothing; the skip stays, because deleting coverage to satisfy the guard would satisfy the check rather than the rule.

- 2026-12-25 — gates view: `GATES.md`, pointed at from the top of this README. commit: 605348c. proves: the ten gates are stated in one place with their acceptance criteria cited to the owner's own messages (`ingressevent-01MAQ1MDMBSES76FPNY9GKW6BP`, `ingressevent-01MAQ1Z30KQS6QW73HSGK6N17S`, and the corrections in `ingressevent-01MAQ231WTSR2ZQ6RHYFK105Z2`), each gate's state derived from a file and a commit rather than asserted, and the distance stated as evidence: gate 0 partial on the licence's legal review and the third-party inventory, gate 1 partial on a corpus measurement and merged-tree CI, gate 4 partial at one slice of eleven, and gates 2, 3, 5, 6, 7, 8 and 9 open with no evidence. leaves open: no gate is closed, because none yet carries a numerator, a denominator, a tree and a commit together; and gates 2, 3, 5, 6, 7, 8 and 9 have exit sentences but no numbered acceptance criteria, which the page records as a finding rather than writing criteria for them.

- 2026-12-25 — PL/SQL call layer: `blackbox/callgraph_plsql.py`, `docs/EXIT-PROOF-PLSQL.md`. commit: 1ee43fe. proves: the fixture was red at `d994690` (8 failed on an absent keyword, an absent language key and an undeclared grammar) and passes as 9 tests; PL/SQL resolves 1,368 of 7,188 call sites on alexandria-plsql-utils at `ada4875` and 2,650 of 6,727 on utPLSQL at `11b81f1`, with every refusal counted by its own reason, and the two refusals PL/SQL needs — a subscript written like a call, and a qualified name that is a package member or a record method — are the layer's own rules rather than the C# layer's. leaves open: the grammar is 0.1.0 with one release and does not parse 3 of 114 and 26 of 190 package files, which is a file rate and not part of the call share; it is pinned by version and by hash and reached through one adapter rather than owned; a `.sql` script is a separate population and none of its 365 call sites resolves; the share is a property of the tree and the figures excluding subscripts (24.07% and 41.08%) are printed beside the figures that include them.

- 2026-12-26 — cross-repository role pin: `blackbox/roster.py`, `tests/test_v179_the_roster_is_a_contract_and_a_gate.py`. commit: 3be95c3. proves: the ten roles are one table in two repositories rather than two tables with one name - `ROLE_TABLE_SHA256` is the sha256 of the ten rows in one canonical form and `role_table_digest()` computes it from the data, so a role edited here fails here (46 tests in the file, one more than the 45 that carried the applier separation). leaves open: the pin is a constant on each side, not a check that reads the other repository, so a change made in `curated-arsenal` alone is caught there and not here until this constant is updated with it; and the applier's four shared refusals are not raised on the other side at all, which its own `NOT_RAISED_HERE` states one code at a time.

- 2026-12-26 — roster corrections: `blackbox/roster.py`, `tests/test_v179_the_roster_is_a_contract_and_a_gate.py`, `docs/AGENT-ROSTER.md`. commit: 3bde23c. proves: the six blocking corrections the owner named are mechanisms rather than sentences - a grant naming the role it grants is refused (`self_granted_permission`), the chain's claim is narrowed to what it proves and two closures are added for absence (an expected sequence that names a step with no entrance, and an anchor published outside the process that catches a truncated tail), a supported claim cannot leave without a verification by another role, the secret check's basis is stated as known values with both limits, the refusal denominators are one table of 36 codes with a test that fails when the page drifts, and the contract/test sentence now makes the approved contract the reference; 51 tests in the file, one per refusal, up from 46. leaves open: the mint is still a callable in the same process, so a role that imports the module can grant itself and only the coordinator outside the process closes that - named in `ready_for_live()` and not built; the anchor needs a caller that actually publishes the head digest into the run record, which no path does yet; and the full suite could not run in the agent's environment (Python 3.10 while tests import tomllib), so this commit carries its own file green and not the gate.

- 2026-12-26 — roster tightenings: `blackbox/roster.py`, `tests/test_v179_the_roster_is_a_contract_and_a_gate.py`, `docs/AGENT-ROSTER.md`. commit: 196c4d2. proves: the four tightenings are mechanisms - a permission names the agent it is for and the session it was minted against, so a string is refused (`minting_identity_not_a_capability`), a minting session belonging to the agent it is given to is refused on identity rather than role (`self_granted_permission`, with the same agent under a second role held as a case), and a permission for one agent used by another is refused; the plan is sealed before the first step and `verify_record` compares the entrances against the sealed plan in both directions while the anchor carries the plan's hash beside the head; judged claims (`SUPPORTED` and `REFUTED`) need a verification by another agent binding the claim, its verdict and the pack's hash, and an `UNKNOWN` claim leaves with its gap named; the refusal table is a partition of 41 codes in four disjoint groups summing to the total, asserted rather than stated; 56 tests in the file, one per refusal, up from 51. leaves open: the mint is still a callable in the same process, so a disguised minting identity is not caught and the absence of a self-grant is not established - the coordinator outside the process is named in `ready_for_live()` and not built; the anchor needs a caller that publishes the plan hash and the head into the run record, which no path does yet; and the full suite could not run in the agent's environment (Python 3.10 while tests import tomllib), so this commit carries its own file green and not the gate.
