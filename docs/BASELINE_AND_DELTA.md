# Baseline and Delta

The product exists to answer one question: what does a change affect? A baseline
freezes one analysis so a later one can be compared with it, and a delta says
what moved between them.

> **The limit of this claim, and where it is recorded.** The engine reads one tree at a
> time. Comparing two trees is what a baseline and a delta are for, and it is not yet
> built, so this file describes a comparison the product cannot make today. The owner's
> ruling of 31 December 2026 keeps that gap as a deferred, gated plan item -
> `docs/PROGRAMME.md` section 13 - and keeps the claim above unchanged until the
> six-fixture package named there passes.

A delta that overstates what changed is worse than no delta: it reports a fix
nobody made, a defect nobody introduced, or both. So most of this file is about
what a delta may not say, and the code is arranged the same way:
`blackbox/baseline.py` freezes, `blackbox/delta.py` compares and refuses.

## A baseline

A baseline is a named, immutable record of one completed analysis. It answers
two questions: what did this analyser find in this tree, and what did it not
read? It holds exactly three parts, because a difference can be attributed to
the code only when the other two are known:

| Part | What it holds | Why it is needed |
| --- | --- | --- |
| The analyser | Product version, identity scheme, the adapter set with maturity, a digest of the rule and adapter sources, and the input budget, combined into one `analyser_digest` | If it changed, a difference in findings is not evidence about the code |
| The tree | `tree_digest`, a digest of sorted (path, sha256) over the files the analysis listed | If it changed, "a new finding" may be a different tree |
| The items and the files | Every finding's shape and id beside its place; every file's outcome beside whether it was read whole | This is what a later run is compared against |

Each file's record says two separate things: the language the detector named, and
what was read. A file whose language no analyser knows is still read as text by the
secret pass, so its record carries `read_as: text` and `read_whole` is true for it,
while `outcome` stays `not_analysed` with the reason `unknown_language` - no language
rule looked at it, and the denominator must not pretend otherwise. A file over the
text budget was read by nothing, and its reason says `over_budget`. Every
`not_analysed` file carries one of those reasons, and `coverage.reasons` counts them:
a file counted as not read with no reason beside it is the defect this record exists
to prevent.

The id of a baseline is the digest of its own body, timestamps excluded, and
`Baseline.load` refuses a document whose id does not match the body it carries.
There is no update path: a wrong baseline is replaced by a new one under a new
name, and the delta says which two it compared.

`tree_digest` is taken over the analysed set, not over the directory. A file that
moves out of the analysed set and into an ignored directory therefore leaves the
digest exactly where a deletion of the same file leaves it, and that is the one
case where the digest cannot be read as "the tree did not change". The walk's
record of the directories it did not enter is what separates the two, and the
next section is that record.

### What the walk did not enter

A walk that skips a directory is not a walk over a smaller tree, it is a walk
with a hole in it, and a hole that is not written down reads as absence. The
walk records every directory it did not enter with the rule that stopped it
(`blackbox.paths.PrunedDirectory`): an ignored name such as `bin`, `obj` or
`node_modules`; a symlinked directory, which is not followed; a directory that
could not be listed. The baseline carries that list in `limits['walk']['pruned']`
and repeats it in its summary, so two snapshots of the same analysed set can be
told apart when one of them pruned something the other did not.

What the list does not carry is the content of those directories. When a delta
has to decide whether a file was removed, it reads them: it takes the file's
sha256 and its size from the baseline, walks the pruned directories, and hashes
only the files whose size matches. That is the difference between a deletion and
a move into a build directory, and it is read from the tree rather than guessed
from the path.

That reading is a second reading of a second moment, so it is recorded as one.
Each pruned directory's record carries what it held when the walk ran - a file
count and a stat-only digest over its files' paths and sizes, no contents - and
the comparison recomputes both before it reads anything. The row carries
`content_read`: `read_at`, `pruned_at_walk`, `pruned_at_read` and `same_tree`. A
tree that changed between the walk and the comparison is a tree the snapshot
never saw, and the row refuses with cause `content_changed_since_the_walk`
rather than using the reading - including when the reading found nothing, which
would otherwise become a removal of a file that was in the tree when the
snapshot was made. A row that read the tree always carries the record; a row
that read nothing carries none.

The alternative was to freeze the content of the pruned directories into the
snapshot, hashes included, so both sides are documents read the same way. It is
not taken, because it does not remove the skew it looks like it removes: an
inventory is also a reading of one moment, and comparing two inventories from two
moments has exactly the same gap. What it adds is a full hash of every file in
`node_modules`, `.venv` or `.git` at every baseline, and either a much larger
document or a cap that turns ordinary removals into refusals. Recording when the
second reading happened, and refusing when the tree under it moved, answers the
same question at the cost of a walk.

### One id space

`from_tree` takes the ledger's collected findings, where `unique_or_raise`
already guarantees one id per item. The report assigns identities per collection
(findings, risk rows, evidence items), so one `stable_id` can name two different
items in two collections; a delta that merged them would read two unrelated
items as one. `from_report` takes the report's finding rows, which carry the
shape the report computed, and records in `limits` that a report row carries
neither the excerpt nor the enclosing method.

### Shape first, id second

`docs/FINDING_IDENTITY.md` states the rule: a delta groups by `identity_shape`
and treats the id as the row. A copy that was one of several and is now alone
keeps its shape and takes the bare shape as its id, so an id-only comparison
sees one fix and one new finding where nothing changed.

## When a baseline is taken

- Only on an explicit request, never at the end of a scan. A reference point that
  moves on its own cannot answer "since when".
- Only from a completed analysis: `limits['run_complete']` is false for a run
  that failed or was resumed, and such a snapshot cannot be one side of a delta.
- From a run with gaps, yes, but the gaps are recorded per file and counted in
  `coverage`, and the delta then reports itself as partial.
- Never rewritten.

## What a delta says

Every shape lands in exactly one label, and each row carries a cause, the
evidence for it, and a sentence a reader can check.

| Label | When | What it claims |
| --- | --- | --- |
| `appeared` | Present now, absent from the baseline, and every condition in the next section holds | This shape is here and was not |
| `gone` | In the baseline, absent now, and the place it lived was read whole this time (or the file is gone from the tree) | The analyser looked and did not find it |
| `changed` | In both, and a fact a reader acts on moved: file, line, severity, identity status, occurrences | Before and after, per field |
| `unverified` | In the baseline, absent now, and this comparison cannot say why | Nothing. It carries the reason |
| `unchanged` | In both, nothing moved | Counted |
| `newly_visible` | Present now, and the baseline could not have seen it | Not new; the baseline did not read that place |
| `identity_rebased` | The shape was here before under another id | The number of copies changed; this is not a fix |

`newly_visible` and `identity_rebased` are refusal labels: they replace
`appeared` when the evidence for "new" does not hold. There is no vocabulary of
fixed or resolved anywhere in a delta. Presence is what a comparison can
establish; correctness is not.

Fields are compared only where both sides recorded them in the same form, and
`compared_fields` says which those were. A field one side did not record, or
recorded as an index where the other recorded a label, is not a change.

### What the shape comparison cannot see

The labels above are about shapes, so a change that produced no shape is invisible
to them, and silence reads as "nothing happened". Two kinds of change land there:

- a file the tree gained that produced no shape. When the run read it whole, the row
  is `appeared` with cause `file_added` and shape `file:<path>`, and it says the file
  carries nothing this comparison reports. When the run did not read it, the row is
  `unverified` with cause `coverage_changed` and names the outcome and the reason -
  a file nothing read is not a file with nothing in it. A file whose content the
  baseline already holds at another path is not a row at all: that is an occurrence
  of a known content, not something new.
- a directory the walk did not enter whose recorded content changed. Such a directory
  is outside the file list and outside `tree_digest`, so a file added inside one
  leaves no trace in either. The walk records what it held - a count and a stat-only
  digest - and a row with shape `pruned:<path>` says the record moved, names the rule
  that kept the walk out, and states that this comparison cannot say what changed
  inside it.

Both rows are refusals or file-level facts; neither is a claim about a finding.

### The group layer

One edit produces one `gone` and one `appeared`. Reported flat, that reads as
one fix and one new defect: true of the shape, false of the intent. So a delta
also emits `edit_candidates`: one gone and one appeared in the same file, under
the same enclosing method, no more than three lines apart. It is labelled a
guess, it never replaces the two rows, and it never turns either into a verdict.

## The evidence gate

An entry may say a finding is new only when all five conditions hold. Each
failure has its own label, so the reason sits on the row.

| # | Condition for `appeared` | If it fails |
| --- | --- | --- |
| N1 | The current run completed | The delta is refused (exit 4) |
| N2 | The analyser digest is identical on both sides | Label stays `appeared`, cause becomes `analyser_changed`, and the delta's attribution becomes `analysis_changed` |
| N3 | The baseline recorded the item's file as analysed, read whole, with no error, or the file was absent from the baseline's list | Label `newly_visible`, cause `coverage_changed`, with the baseline outcome named |
| N4 | The shape is absent from the baseline items grouped by shape | Label `identity_rebased` |
| N5 | The excerpt is recorded and not empty | Label `unverified`, cause `excerpt_missing` |

The mirror for `gone`:

| # | Condition for `gone` | If it fails |
| --- | --- | --- |
| G1 | The current run completed | Refused (exit 4) |
| G2 | The analyser digest is identical | Cause `analyser_changed`; the row is not a claim about the code |
| G3 | The file is in the current list and was analysed, read whole, with no error. A file absent from the list is `file_removed` only when the deepest existing ancestor of its path is still in the tree, the walk covered every directory that could hold it, and no file in the tree carries its content at a path it was not at before | Present but not analysed, partial or truncated: `unverified` with the reason. No ancestor present: `unverified`, cause `outside_current_tree`. Its content at a new path: `unverified`, cause `content_present_elsewhere`. A pruned directory this snapshot cannot read: `unverified`, cause `content_not_read`. A pruned area that changed between the walk and the comparison: `unverified`, cause `content_changed_since_the_walk` |
| G4 | The shape is absent from the current items grouped by shape | `identity_rebased` |
| G5 | The adapter's maturity and what a zero means travel with the row, in the wording `LIMIT_BY_MATURITY` already holds | The row cannot be read as clean, so it is not emitted |

One rule cuts across both: if the analyser and the tree are identical on the two
sides and a shape is present on only one, the difference is an instability in the
analysis, not a change in the code. Those entries are `unverified` with cause
`analysis_unstable`.

## What a delta refuses

1. No disappearance where the place was not read: not analysed, discovery-only,
   unreadable, an analysis error, truncated input, or a skipped ancestor.
2. No attribution to the code when the analyser changed.
3. No id change reported as a fix: grouping is on shape.
4. No verdict words: `gone`, never "fixed" or "resolved".
5. No zero-means-clean in a heuristic or experimental language.
6. No removal claim from a skip: an ignore rule, a path outside the root, or a
   binary is not a deletion. Removal needs the file absent while its parent is
   present, and it needs the content to be nowhere in the tree: a file whose
   sha256 is in a directory the walk did not enter was not removed: its content
   is there, and whether it was moved or copied is not a question the content
   answers. When
   the snapshot cannot read the directories it pruned, it does not claim a
   removal at all.
7. No comparison across two projects, and none over a run that did not complete:
   refused, exit 4.
8. No complete-sounding headline over an incomplete pair: if either side has
   files it did not read whole, the headline says partial and gives both counts.
9. No silent pairing: `edit_candidates` is a labelled guess and the two rows stay.
10. No field compared where one side did not record it in the same form.
11. No comparison across two input-contract versions, and none over a record that
    does not name one: `different_schema_version` when the two sides were produced
    under different contracts, `schema_version_missing` when a side carries no
    version at all. The version defines what the hashes cover and what the record
    counts, so a difference between two of them is the contract, not the code.

Refusal 7 changed while this was built. The first draft also refused a delta
across a moved tree root. Paths in a baseline are relative, so a moved root is
invisible to the comparison and harmless, while a genuinely different tree at the
same relative paths is indistinguishable from a legitimate one - the rule could
not be enforced and would only have fired on a case that does not exist. What
replaces it is the instability rule above, which is checkable: identical tree
digest and identical analyser with a different result is a defect in the
analysis, and it is reported as one.

Refusal 6 changed for the same reason, after a measurement caught it. A file
that carried a finding was moved into `bin/` beside it and the delta said
`gone` with cause `file_removed`: the ancestor test found the directory above the
file still present, and the file itself was absent because the walk never entered
`bin`. The deletion of the same file produced the same rows and the same cause,
so the delta claimed a removal that had not happened. The ancestor test was not
wrong about the ancestor; it was answering a smaller question than the one the
row states. It now also asks where the content went, and `file_removed` needs the
content to be nowhere in the tree.

What this still does not catch. The check is on content, so a file that was moved
*and edited* has no matching sha256 and is still reported as removed; the size
prefilter and the sha256 both miss it, and nothing in the snapshot could catch
it without reading the destination as source. A file that was copied into a
pruned directory and then deleted from its old path is refused rather than
reported as removed, which is the conservative direction but not the true one. A
delta whose current snapshot was read from a document has no tree to read, so it
refuses every removal in a tree that pruned anything, and says so with
`content_not_read` rather than claiming the removal. The digest that detects a
tree changing under the comparison is paths and sizes, so a change that keeps a
path and its size - an edit in place, a file replaced by one of the same length -
is not detected; that is the moved-and-edited limit again, one step earlier.

## Artifacts and commands

- `baselines/NAME.json`, schema `blackbox.baseline.v1`, with `baseline_id` over
  the canonical body.
- `delta.json`, schema `blackbox.delta.v1`, carrying both snapshots' summaries,
  the attribution, the compared fields, the counts, the coverage of both sides,
  the refusals that fired with their counts, and the entries.
- Exit codes: 0 produced, 1 a `--fail-on` policy triggered, 2 usage, 4 refused.
- `scripts/measure_baseline_delta.py` measures a baseline and the deltas after two
declared edits, a move into an ignored directory and a deletion, and exits
non-zero when the two read the same. The corpus it was last run on is
JamesNK/Newtonsoft.Json at `52fa3ae`, 1,176 files and 38 items, tree digest
`1859751f6e95c4de`: the move reads `unverified` with cause
`content_present_elsewhere` and names `Src/Newtonsoft.Json.Tests/bin/App.config`,
and the deletion reads `gone` with cause `file_removed`.

## What is not built yet

The command line (`blackbox baseline`, `blackbox delta`) and the Markdown page
are the next phase. Two shipped defects are addressed after that, and neither is
fixed by this work: `repo/verify.py` still calls a fingerprint set difference
"fixed", and the ledger still marks an item `RESOLVED_EXTERNALLY` when the file
it lived in was not analysed. The collector now records that fact
(`ledger_unreadable`, `ledger_partial`, and a per-file outcome), which is what
both fixes need, but the decisions they change are the owner's.

## The tests

`tests/test_v151_baseline_delta.py` holds one test per condition and one per
refusal, plus the reformat that must produce no entry, the unreadable file that
must not stop a run, and the adapter that raises and must leave a partial
outcome rather than a clean one. The last four hold the move: the walk records
the directories it did not enter, a move into one is not a removal, a deletion
in the same tree still is, a snapshot that cannot read what it pruned refuses,
and a copy that was always there does not turn a deletion into a move.
