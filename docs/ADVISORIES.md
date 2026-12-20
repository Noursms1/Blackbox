# Severity vocabulary and advisory mapping

Phase 1: one vocabulary for severity, and advisories matched offline without
inventing a match.

## The severity vocabulary

`blackbox/severity.py` is the only place a band is defined. Five levels, in
ranking order:

| Band | What it means |
| --- | --- |
| `critical` | exploitable without preconditions, or it removes a control the system depends on |
| `high` | exploitable with ordinary access, or it silently corrupts data |
| `medium` | a real weakness whose exploitation needs a condition the code does not guarantee |
| `low` | a weakness with limited effect, or one that needs an unlikely position |
| `unranked` | no severity was established; **this is not a low severity** |

Two mappings, and no others:

- `band_for_cvss(score)` uses CVSS's own qualitative thresholds: 9.0 and above
  critical, 7.0 high, 4.0 medium, 0.1 low, and no score is `unranked`.
- `band_for_severity(word)` normalises a word from any source (`moderate` is
  `medium`, `info` is `unranked`) into the same five.

`value_for(band)` returns the numeric weight the engine already used
(`critical` 7, `high` 5, `medium` 3, `low` 2, `unranked` 1), so introducing the
vocabulary moved no score. A test asserts every severity the engine emits is
already a member of the vocabulary, so the two cannot drift apart.

## Advisory mapping

`blackbox export advisories --manifest package.json --db <snapshot> --out mapping.json`

Three rules, each visible in the output:

1. **The source is a local snapshot.** It carries a source, a date and the
   sha256 of the file it was read from, and every match records all three. No
   network call is made, and nothing is fetched at run time.
2. **A package is matched only when its identity is known.** The engine's
   inventory is files and symbols; a `.frm` file or an `ADODB` reference has no
   package identity, so it is reported under `unresolved` with that reason. It
   is never guessed into a package name.
3. **No advisory is not safe.** A package with no matching entry is listed under
   `no_advisory` with the note "this is not a statement that the package is not
   vulnerable". `matched`, `unresolved` and `no_advisory` are three separate
   lists with three separate meanings.

A match carries `claim: "structure"` and a `basis` that says exactly what was
established: the version is affected by the advisory, not that the vulnerable
path is reachable from this code. The claim vocabulary is the export's, imported
from `blackbox/export.py`, so the two cannot disagree.

## What this does not do

- It does not resolve packages. It reads a manifest you name (`package.json`,
  `requirements.txt`) and matches what that manifest states.
- It does not fetch advisories, and it ships only a three-entry sample snapshot
  for testing the mapping. That file says what it is.
- It does not rate the project. A matched advisory is a fact about a version;
  whether this code reaches the vulnerable path is a separate question the
  engine's reachability work answers, and it answers it as unproven where it
  cannot prove it.
