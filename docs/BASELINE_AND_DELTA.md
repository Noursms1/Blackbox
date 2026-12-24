# Baseline and Delta

The product exists to answer one question: what does a change affect? A baseline
freezes one analysis so a later one can be compared with it, and a delta says
what moved between them.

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

The id of a baseline is the digest of its own body, timestamps excluded, and
`Baseline.load` refuses a document whose id does not match the body it carries.
There is no update path: a wrong baseline is replaced by a new one under a new
name, and the delta says which two it compared.

`tree_digest` is taken over the analysed set, not over the directory, so a change
in an ignored directory cannot move it: nothing there can change a finding.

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
| G3 | The file is in the current list and was analysed, read whole, with no error. A file absent from the list is `file_removed` only when the deepest existing ancestor of its path is still in the tree | Present but not analysed, partial or truncated: `unverified` with the reason. No ancestor present: `unverified`, cause `outside_current_tree` |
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
   present.
7. No comparison across two projects, and none over a run that did not complete:
   refused, exit 4.
8. No complete-sounding headline over an incomplete pair: if either side has
   files it did not read whole, the headline says partial and gives both counts.
9. No silent pairing: `edit_candidates` is a labelled guess and the two rows stay.
10. No field compared where one side did not record it in the same form.

Refusal 7 changed while this was built. The first draft also refused a delta
across a moved tree root. Paths in a baseline are relative, so a moved root is
invisible to the comparison and harmless, while a genuinely different tree at the
same relative paths is indistinguishable from a legitimate one - the rule could
not be enforced and would only have fired on a case that does not exist. What
replaces it is the instability rule above, which is checkable: identical tree
digest and identical analyser with a different result is a defect in the
analysis, and it is reported as one.

## Artifacts and commands

- `baselines/NAME.json`, schema `blackbox.baseline.v1`, with `baseline_id` over
  the canonical body.
- `delta.json`, schema `blackbox.delta.v1`, carrying both snapshots' summaries,
  the attribution, the compared fields, the counts, the coverage of both sides,
  the refusals that fired with their counts, and the entries.
- Exit codes: 0 produced, 1 a `--fail-on` policy triggered, 2 usage, 4 refused.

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
outcome rather than a clean one.
