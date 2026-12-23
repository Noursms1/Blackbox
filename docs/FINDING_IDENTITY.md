# A finding's identity

A finding is looked at twice: once by the person reading the report, and once by
the engine on the next scan. If those two see different identities for the same
finding, the second reading is worthless - it reports a fix nobody made, a defect
nobody introduced, or both.

This file states the rule, what it cannot do, and the measurement that shows what
it costs on a real tree.

## The rule

One identity rule, used by the report and by the ledger: `blackbox.identity`.

An identity is the shape that produced the finding:

- the **kind** - the rule or family that produced it, by its title;
- the **method** - the nearest definition at or above the line, in that file, or
  `<module>` when the tree has no symbol there;
- the **template** - the finding's excerpt with comments removed, whitespace
  collapsed, and every literal value replaced by a placeholder.

What is not in it: the file path, the line number, and every literal value. A
value in an identity splits one finding into one per value - a statement that
joins a name into a query would become a new finding for every name it is tested
with, and a secret a new finding each time it is rotated.

## What it cannot do

Two findings whose kind, method and template are all the same are the same
content, and nothing inside the content can tell them apart. The engine does not
pretend otherwise, and it does not pick one:

- each copy gets an id built from its own place: the file, and - when one file
  holds more than one copy - the copy's order in that file;
- the copy is marked `identity_status: collision`, and `identity_occurrences`
  says how many items share the shape;
- `identity_note` names every place involved.

The cost of that, stated rather than hidden: renaming a file, moving a copy into
another file, or deleting an earlier copy changes the id of a copy. A copy that
was one of several and is now alone keeps its `identity_shape` and takes the bare
shape as its id, so a delta that reads the id alone sees one fix and one new
finding where nothing about the finding changed. A delta must therefore group by
`identity_shape` and treat the id as the row it is tracking, which is what the
ledger exports: `identity_shape` is the content, the id is the row.

Two findings that differ in kind, method or template are two identities, always,
including two findings of the same kind in one file. A hash that merged those
would be worse than one that split them: a lost finding reads as a fixed one.

## In the ledger

The ledger stores four facts beside every item, and the scheme that wrote them:

| Column | Meaning |
| --- | --- |
| `fingerprint` | the item's id in this project; unique per item |
| `identity_scheme` | `blackbox-shape-1`, or `legacy` for a row written before this rule |
| `identity_shape` | the shape alone, with no place in it |
| `identity_status` | `unique` when the id is the shape and nothing else, `collision` when it carries the place |
| `identity_occurrences` | how many items in this project share the shape |

A row written under the previous rule (reason code + path + excerpt) is re-keyed
once, in the first scan after the upgrade, on the three facts it was keyed by. It
keeps its status, owner and decision note, and the scan records one
`identity_rekeyed` entry in the audit log saying how many rows moved. Without
that step an upgrade would close every item as resolved and open a new one beside
it, and the first delta after the upgrade would be false in both directions.

Where two legacy rows were indistinguishable by those facts - the old key carried
no line, so two copies in one file looked alike - which row took which new id is
arbitrary, and the audit entry says so.

## The measurement

`scripts/measure_identity_stability.py` applies three mutations to a copy of a
real tree and counts how many identities change, under the old rule and the new
one. The tree is never modified.

| Tree | Findings | ids that carry a place | Reformat: shape / old | Every file moved: shape / old | One statement edited: shape / old |
| --- | --- | --- | --- | --- | --- |
| `blackbox/` (this repository's own source) | 24 | 11 | 0 / 0 | 11 / 24 | 1 / 1 |
| `archive/cipherlang-export-2026-11-15/blackbox-tree` | 23 | 6 | 0 / 0 | 6 / 22 | 1 / 1 |
| `tests/fixtures/legacy_sample` | 7 | 0 | 0 / 0 | 0 / 7 | 2 / 2 |

Read the table as three statements:

- **A reformat changes no identity under either rule.** Trailing space, blank
  lines and indentation are not evidence, and neither rule treats them as any.
- **Moving every file changes almost every id under the old rule (24 of 24, 22 of
  23, 7 of 7) and only the ids that carry a place under the new one.** That is the defect this rule exists to fix:
  the path was the identity. Under the new rule a finding in a file that moved
  keeps its id, unless its shape is duplicated, in which case the id already says
  it rests on the place.
- **An edit to a statement changes that statement's identity and nothing else.**
  One edit, one identity, in both rules: an edit is supposed to move a finding.

The same measurement on `tests/fixtures/legacy_sample` also shows the other half
of the old defect, in the fixture the regression gate uses: the report states
seven findings and the ledger stored five, because two pairs of different findings
shared a line and the old key merged each pair into one row. The ledger now stores
seven. `tests/test_v142_identity_across_scans.py` holds that number.
