# Gate 1 six-state rollup, mapped from the input manifest

Status: draft for the owner's review, 25 December 2026.
Scope: how the six states of gate 1's inventory equation are produced from the four
states the input manifest actually records. This is a presentation layer over one
source of truth, not a second one.

## 1. Why this exists

Gate 1 states the inventory equation as:

    Total Discovered = Analysed + Counted Only + Unsupported + Skipped + Failed + Excluded

The input manifest records four final states for a regular file: `eligible`,
`ingestion_refused`, `rule_excluded`, `analysis_ineligible`, each with a named
refusal reason where it applies. Six is not four, and the difference is not
cosmetic: the six-state view separates kinds of failure that the manifest's four
states keep together on purpose, because the manifest's job is to say what it read,
and gate 1's job is to say what the report can claim.

So the rollup is a mapping, with three rules:

1. It reads only the manifest and the analysis run. It stores nothing.
2. Every file in the subject denominator lands in exactly one of the six states.
3. A state that the manifest cannot fill is never guessed. It is marked pending
   until the layer that can fill it has run.

## 2. Which input fills which state

| Six-state | Filled by | Why |
|---|---|---|
| Analysed | the analysis run | the manifest never ran a parser, so it cannot say this |
| Counted Only | manifest | the file was counted and is not analysable as text |
| Unsupported | manifest | no parser for this kind, or the content is not present here |
| Skipped | manifest | a declared limit or an absent file, not a failure |
| Failed | manifest | it was there to be read and could not be read |
| Excluded | manifest | a rule or the subject boundary put it out of scope |

The consequence is deliberate: before the analysis run happens, the rollup reports
five states and marks the sixth pending. It does not print `Analysed: 0` as though
nothing was analysable, and it does not print the eligible count as analysed.

## 3. The mapping

Each row is a manifest state, plus the reason where the state has more than one.
The right-hand column is the only place a file can land.

| Manifest state | Reason | Six-state |
|---|---|---|
| `eligible` | — | Analysed (by the analysis run; pending until then) |
| `analysis_ineligible` | `binary_not_text` | Counted Only |
| `analysis_ineligible` | `no_parser` | Unsupported |
| `ingestion_refused` | `lfs_content_absent` | Unsupported |
| `ingestion_refused` | `lfs_pointer_malformed` | Unsupported |
| `ingestion_refused` | `submodule_not_initialised` | Unsupported |
| `ingestion_refused` | `over_size` | Skipped |
| `ingestion_refused` | `deleted` | Skipped |
| `ingestion_refused` | `permission_denied` | Failed |
| `ingestion_refused` | `unreadable` | Failed |
| `ingestion_refused` | `conflicted_unresolved` | Failed |
| `ingestion_refused` | `symlink_target_outside_subject` | Excluded |
| `ingestion_refused` | `symlink_dangling` | Excluded |
| `ingestion_refused` | `symlink_target_not_file` | Excluded |
| `rule_excluded` | `generated` | Excluded |
| `rule_excluded` | `vendored` | Excluded |

Every row above is a regular file. Symlinks and gitlinks are not in the six, because
they have their own denominators and their own dispositions in the manifest; adding
them here would break the equation on the first tree that contains one.

## 4. The invariants the rollup must hold

1. **Total.** Analysed + Counted Only + Unsupported + Skipped + Failed + Excluded
   equals the subject denominator: regular files present inside the boundary, plus
   deleted tracked files.
2. **Exclusive.** No file appears in two states. The mapping is a function, so this
   is checkable by construction rather than by inspection.
3. **Reasoned.** Every file not in Analysed carries its manifest refusal reason in
   the report. A state without a reason is a defect, not a summary.
4. **No silent absence.** A file that the manifest discovered cannot be missing from
   the six. If a reason appears that this table does not map, the rollup fails
   rather than dropping the row.
5. **Pending is visible.** With no analysis run, Analysed is reported as pending
   with the eligible count beside it, and the equation is stated as incomplete.

## 5. Worked example, from the fixture tree

A tree of five regular files: two Python sources, a `.gitignore`, a generated file
under `gen/`, and a 4 KB binary, with `max_size = 1024` and `gen/*` excluded.

| Manifest | Six-state |
|---|---|
| `eligible`: a.py, pkg/b.py | Analysed: 2 (pending until the analysis run) |
| `rule_excluded`: gen/out.py | Excluded: 1 |
| `ingestion_refused` `over_size`: big.bin | Skipped: 1 |
| `analysis_ineligible` `no_parser`: .gitignore | Unsupported: 1 |
| — | Counted Only: 0, Failed: 0 |

2 + 0 + 1 + 1 + 0 + 1 = 5, which is the subject denominator. The same tree with the
analysis run finished and both Python files parsed gives Analysed 2 and the equation
still closes.

## 6. The two classifications, as decided

Both were proposals; both are now decisions, and both are reversible on the owner's
word by changing one word in this table and one word in the fixture.

- **A deleted tracked file is Skipped, not Excluded.** It was inside the boundary;
  its absence is not the same as being out of scope. Excluded would say the file was
  never part of the assessment, which is the opposite of what a deletion means.
- **A binary file is Counted Only, not Unsupported.** It was read as bytes and
  counted; what is impossible is the text analysis only. Unsupported would claim more
  was impossible than actually was.

## 7. What this document does not do

It does not define the analysis run's own states, it does not change the manifest,
and it does not decide what a report is allowed to claim from a state — that belongs
to the claims register, which is a view over the capability register and comes after
this map. The tests that hold the invariants in section 4 come next, as failing
fixtures, before any rollup code exists.
