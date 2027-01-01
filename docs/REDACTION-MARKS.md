# The mark a client report carries where a secret was

A report is shared with the client whose code it is about. Where a credential was found,
the value is replaced; the finding stays. This file states what the replacement is, why it
is an ordinal and not a digest, where the register behind it lives, and what it cannot do.

## The rule

Ruling of 2 Jan 2027, on a proposal that marked each value with a short hex taken from a
hash of it:

> The mark the client sees must not be derived from the secret. Even keyed, it exposes the
> report to questions about the key, to a leak of the key, and to comparison, and none of
> that is any use to the client.

So the report carries an **ordinal**: `[REDACTED-1]`, `[REDACTED-2]`, and so on, one
number per distinct value within one engagement.

What the client learns from a number is real and is the point: *this* value is in four
places. What the client cannot do is turn the number back into anything about the value.
It is not a hash, a prefix of one, a truncated HMAC, or a stable id shared with any other
report.

## What the number means, and what it does not

| Fact | What holds it |
| --- | --- |
| the same number twice is the same value | within one engagement |
| a number is not comparable across engagements or clients | always: each engagement has its own register and its own key |
| a value that appears again keeps its number | the register, across runs of the engagement |
| a value seen for the first time takes the next number | the register's highest ordinal plus one; numbers are never reused |
| a report written before this scheme carries `[REDACTED]` with no number | `report.json` says which scheme it was written under |

Every report says all of this about itself: `report.json` carries a `redaction` block
(`scheme`, `mark`, `engagement`, `value_definition`, `fingerprint`, `note`), and the page
prints it in the section "How a hidden value is marked". A reader comparing an old report
with a new one is told, by the report, that a new number beside an old mark is not a
changed value.

## Where the register lives

Inside the tool the value is identified by a **keyed fingerprint**, and the fingerprint
and its number are rows in the evidence register:

```
redaction_engagements(id, name, created_at)
redaction_marks(engagement_id, ordinal, fingerprint, alg, value_definition,
                first_seen_at, last_seen_at, sightings)
```

- The fingerprint is `HMAC-SHA-256(key, "secret-value/1" || 0x1f || value)`. The domain
  separator keeps a fingerprint from ever equalling a link digest of the same bytes.
- The key is **per engagement**: 32 bytes, mode `0600`, written under
  `<blackbox home>/redaction-keys/<engagement>-<hash>.key`, beside the database and never
  in it. `alg` records `hmac-sha256:<key id>` on every row, so a row says which key
  generation made its fingerprint, the way `blackbox/linkdigest.py` does for a patch.
- Nothing derived from the value reaches the report: no fingerprint, no key, no key id.

The register is per engagement, not per project or per scan, because the number has to
survive a re-scan of the same code. `blackbox <path> --out <dir> --engagement <name>`
opens it, keeps it open across the analysis and the write, and prints how many distinct
values it recorded.

## A client bundle is written for an engagement, or it is not written

The writer refuses a bundle that has neither an engagement nor an explicit choice
(`redaction_marks_required`), and the command refuses a run that has neither
`--engagement` nor `--unlabeled`. Neither is a default, because a report that silently
carries no number looks complete and is not: the numbers of a report written before its
values had fingerprints cannot be recovered afterwards, and a client comparing it with the
next report has nothing to compare.

- `--unlabeled` is the explicit internal report: plain `[REDACTED]`, and the report
  declares `unlabeled/1` so nobody reads it as a numbered one.
- `--engagement <name>` is the client report.
- Both at once is refused (`report_engagement_and_unlabeled`).

**Opening an engagement is its own step.** `blackbox engagement create <name>` opens one:
its own row, its own key, its own numbering. A report never creates an engagement, so a
mistyped name is refused on the report path (`redaction_marks_engagement_unknown`) before a
mark or an artefact is written, instead of opening a second sequence beside the real one.
Running `engagement create` again for a name that exists changes nothing and says so.

**An engagement name is a file name, and the set is closed.** A name is 1 to 64 characters
from `[A-Za-z0-9._-]`, starts with a letter or a digit, and contains no `..`. Anything else
is refused by name (`redaction_marks_engagement_name_refused`) rather than rewritten: a
name this build silently rewrote would be a name whose report cannot be found again, and
rewriting is how `../` leaves a directory.

## The value definition is pinned

`secret-value/1` is the text the detector identified as the value: unquoted and stripped,
in UTF-8, with no case folding, no whitespace collapsing and no length cut. For the fixed
patterns the material is the matched token (the bearer token without the word `Bearer`,
the access key id, the base64 blob, the whole private-key block).

That definition is why the same secret written `API_KEY=abcd1234secretvalue` and
`token = "abcd1234secretvalue"` is one value with one number, and why two different
values stay two. It also means a value written with a different escape inside a quoted
string is a different value under this definition - the honest answer, not a merge.

Changing the definition is a new name. Rows written under one definition are not matched
under another, and the register records which definition wrote each row.

## Re-population: the same secret still there

A later run of the same engagement matches by the fingerprint: the value is fingerprinted
with the same key, the row is found, and the number it already holds is printed again.
So a client can be told "the value at `[REDACTED-3]` is the same one as last month", and
the report shows it without either side ever holding a comparable token.

## What it cannot do

- **A key that is not the one the rows were written under is refused, not applied.** If
  the key file is gone, the register refuses (`redaction_marks_key_missing`); if it is
  present but its key id is not the generation its rows record, it refuses
  (`redaction_marks_key_rotated`) before a single new mark or artefact. Either way the
  answer is to restore the key or open a new engagement for the new key: a rotation
  applied to an engagement that holds marks would see every value as new and make every
  old number name something else.
- **Numbers are not a global counter.** Two engagements both start at 1. A number quoted
  without its engagement means nothing.
- **It is not every artefact yet.** The numbered mark is written by the report bundle
  (`blackbox <path> --out <dir> --engagement <name>`). The ledger export and the proposal
  patches keep the plain marker until they are bound to an engagement; they are internal
  or single-finding documents, and the register is not consulted there. The bundle's
  refusal to be unnumbered is not a claim that those are numbered.
- **A rotation of the mark scheme is a change of format.** Old reports carry `[REDACTED]`
  with no number. `blackbox compare` reads two reports of the same project; a comparison
  that crosses the change is comparing two different formats, and the `redaction` block in
  each report is how a reader can see that.

## The measurement

`tests/test_v190_ordinal_marks.py` holds the properties: one number per value, the same
number wherever the value appears, a new value taking the next number, a second run
keeping its numbers, two engagements sharing neither a sequence nor a key, the report
carrying no fingerprint and no key, the key outside the database file, an unlabeled run
inventing no number, a bundle refusing to be neither, an unknown engagement refused
without opening one, opening an engagement changing nothing the second time, a replaced
key of the right shape and mode refused before any mark, engagement names refused when
they could leave the key directory, a register without its key refusing, and a second pass
over an already-marked line not numbering the mark itself.
