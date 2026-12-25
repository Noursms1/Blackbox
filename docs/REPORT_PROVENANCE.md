# What every number in the report rests on

The product's claim is that BLACKBOX maps a system before anyone changes it:
what is there, what is connected, what could be affected, and where the map is
incomplete. A map is only worth reading if each of its numbers says what it was
measured on, so the report carries a provenance block and every number
references it.

This document is the contract. `blackbox/provenance.py` implements it,
`blackbox/schema/export-v2.json` carries it, and
`tests/test_v189_provenance_contract.py` holds its four locks.

## Four states, not two

| State | What it says |
| --- | --- |
| `measured_this_run` | Computed in this run, from the tree in front of the engine. The entry records the manifest hash of the inputs, the tree's commit when it is a checkout, whether that tree was dirty, the engine's version and commit, and the date. |
| `carried_verified` | Not computed in this run: a number from a corpus outside this repository whose tree, commit, date and config are recorded and still match the engine printing it. |
| `unverified` | Provenance missing, or a re-measurement that did not complete. **The current number is not printed at all.** The reason is printed instead, and an older measurement, when one exists, stays in `last_measurement` with its own tree and its own date. |
| `stale` | A measurement that was valid on a tree, an engine or a config, and then one of those changed. It is known to be old, and it names what moved. |

`stale` never collapses into `unverified`, and the two are treated differently
everywhere:

- a stale number keeps its value, because the value was measured and a reader is
  entitled to it with the change that ended it printed beside it;
- an unverified number keeps no value, because nothing establishes it, and the
  only useful thing to print is what is missing;
- an entry that is unverified carries no invalidator, and an entry that is stale
  carries no reason: a missing fact and a moved fact are different sentences.

The two are also different in the data: `invalidated_by` on a stale entry names
`tree`, `engine` or `config`, with what it was and what it is now. `reasons` on
an unverified entry names one of the codes in `blackbox.provenance.REASONS`,
each of which is a fact somebody can go and record.

## One block, and every number points at it

The tree, the commit, the engine and the date are written once, in the block, not
repeated beside every number:

```json
"provenance": {
  "scheme": "blackbox.provenance-1",
  "states": { "measured_this_run": "...", "carried_verified": "...", "unverified": "...", "stale": "..." },
  "document": { "engine": "blackbox", "product_version": "0.8.7", "method": "..." },
  "entries": [
    {
      "provenance_id": "PB-...",
      "state": "measured_this_run",
      "subject": "the tree this report analysed (1201 files)",
      "source": {
        "tree": "/path/to/tree",
        "manifest_sha256": "...",
        "commit": "...",
        "commit_manifest_sha256": "...",
        "dirty": false,
        "vcs": "git",
        "engine_version": "0.8.7",
        "engine_commit": "...",
        "measured_at": "2026-12-25T09:00:00Z",
        "config": null
      },
      "reasons": [], "invalidated_by": [], "last_measurement": null, "note": ""
    }
  ]
},
"measurements": [
  { "key": "summary.total_files", "provenance_id": "PB-...", "numerator": 1201, "denominator": null, "unit": "files" }
]
```

`provenance_id` is a hash of the entry body, so an entry edited by hand is
refused rather than trusted: the id no longer names what the entry says.

`measurements` has one row per number the report prints: every numeric leaf of
`summary`, including the per-language and per-adapter counts, the coverage
counters and the coverage rate. A count carries `numerator` and no denominator; a
rate carries both. The row carries the unit, so a number is never a bare figure.

## The manifest, the commit and the dirty state

`manifest_sha256` is the hash of the inputs: sorted `(path, sha256)` pairs over
the files the analysis listed, the same construction `blackbox.record.project_digest`
and the baseline's `tree_digest` use. Paths are relative to the analysed root, so
the same tree measured in two directories has the same manifest.

The commit and the dirty state come from git when the tree is a checkout. Three
rules follow, and the fourth lock holds them:

- a clean tree **is** its commit's tree, so the manifest of the one is recorded as
  the manifest of the other (`commit_manifest_sha256`);
- a dirty tree records its commit and `dirty: true`, and **no** commit manifest:
  the files in front of the engine are not the files the commit holds;
- an entry that says `dirty: false` while its manifest differs from the commit
  manifest it recorded is refused. That is a dirty tree reported as its commit,
  which is the one thing this field exists to prevent.

A directory that is not a checkout records `vcs: "none"`, no commit and no dirty
state. That is a fact, not a missing one: a directory has no history to be dirty
against.

## The engine's own identity

`measured_this_run` requires the engine's commit, because a number produced by an
engine that cannot name itself cannot be re-measured or compared. It is resolved
in four places, in order: `BLACKBOX_ENGINE_COMMIT`, a stamped
`blackbox/_build.py`, git in the package root, and pip's `direct_url.json` for a
VCS install.

A build that can name none of them records `unverified` with
`engine_commit_not_recorded` and prints no number. **This is a release step, not
a defect**: an image or a wheel built from a copy of the tree has no `.git`, and
must be stamped with the commit it was built from if its reports are to claim a
measurement.

## A date is not an expiry

What invalidates a measurement is a change in the tree, the engine or the config.
Nothing else. A measurement from last year on the same tree by the same engine
under the same config is still a measurement; one from this morning is stale the
moment the engine moves.

So a measurement entry carries no `valid_until`, and one that carries it is
refused. `valid_until` stays where it belongs: on owner facts, whose answer is
the owner's and can go out of date, and on external facts, whose source states
when it applies. Neither of those is a measurement, and the provenance block does
not pretend they are.

## What the engine carries about itself

The capability matrix in `docs/CAPABILITY-BASELINE.md` is prose, and prose cannot
stop a number being printed without its limits. `blackbox/capability_measurements.json`
transcribes the recorded measurements as data, with the source each one came from,
and the report carries them classified by the same four states.

A record enters that file only with the facts its source states: tree, commit,
date, engine and config. Classification then answers one question per record:

- every fact recorded and the engine that measured it is the engine printing it
  → `carried_verified`;
- every fact recorded, but the engine or the corpus has moved since → `stale`,
  with the change named. A record superseded by a newer one for the same corpus
  is stale on the tree;
- a fact missing, or a re-measurement that did not complete → `unverified`, with
  the reason, no current value, and the old figures isolated.

Only the newest record of a corpus produces rows. Older records stay as entries
that name what replaced them: two rows for one number would be two answers to one
question.

### The first record, and why it was the weakest one

The first row transcribed this way is Ruby on discourse, because a rule that only
survives its strongest case is not a rule. Its entry reads:

- state `unverified`;
- reasons `corpus_commit_not_recorded` and `remeasurement_incomplete`;
- no current value: the row exists, with no numerator, and the page prints the
  reason where the figure would be;
- `last_measurement` holds the figures the baseline carries (lib 9.13% of 54,143
  call sites, app 4.63% of 40,395, plugins 2.89% of 205,596, spec 0.04% of
  159,681) with its own tree and its own date — which is also unrecorded, and
  says so.

### The measurement's identity is the analyser, not the commit

A measurement's identity is not the engine's commit. The commit moves for a
change to the report, to the docs, to the version string, or to a language the
measurement never touched, and none of those can change a number that was already
measured. Treating every commit as an invalidator is formal conservatism, not
epistemic caution.

So a measurement carries a **digest**, per measurement family and per language,
recorded with the algorithm's name and version (`blackbox.analyser-digest-1`).
Inside it:

- the modules that read for that family. The dispatch module is outside: it
  decides which reader runs and does not read. That boundary is a judgement and
  it is versioned with the algorithm, so it can only move on purpose;
- the versions of the dependencies that affect the result, from the installed
  distribution and, for a past commit, from the pins in that commit's
  `pyproject.toml`;
- the family's declared config, canonicalised.

Outside it: the product version, the docs, the report, the export, and every
other family and language. `blackbox/analyser_digest.py` holds the family table,
and `tests/test_v189_provenance_contract.py` holds the boundary: a change to the
PHP extractor does not move the Ruby digest, and no family lists the version
module or the report writer among its sources.

The digest is captured at measurement time and stored in the entry's
`source.digests` as `family:language -> {scheme, digest}`.

### The verdict rule

| What moved | Verdict |
| --- | --- |
| the engine commit, digest unchanged | `carried_verified`; the movement is recorded in `engine_moved` as information about the record, and it is **not** an invalidator |
| the engine commit, digest differs | `stale`, with both digests named in `invalidated_by` |
| the corpus commit | `stale` on the tree, an independent invalidator |
| the config digest | `stale` on the config, an independent invalidator |
| a corpus commit that was never recorded | `unverified`; the digest does not repair a missing corpus commit, and Ruby on discourse stays exactly where it was |

### Old records are judged, not stamped

A record measured before the digest existed is not given one by wording. Its
digest is **derived** from the engine commit the record names: the analyser
sources and the dependency pins are read from that commit's own tree
(`analyser_digest.at_commit`), and that derivation is the code, not a number typed
into the record. A commit this clone does not hold derives nothing, and the
record it belongs to stays `stale`.

### The state of the transcribed records today

Measured at this commit: the newest arsenal record is `carried_verified`. It was
measured by `0.8.6@3788f0a`, the engine printing it is a later commit, and the
digest is unchanged, so the movement is recorded as information rather than as a
reason to distrust the number. That is the whole point of the rule: the version
moved from 0.8.6 to 0.8.7 in the same change that added this contract, and that
movement does not invalidate a number the analyser did not change.

The other two arsenal records are `stale` on the tree, because the corpus moved
and a newer record says so; the oldest is stale on the engine as well, because
the analyser really did change between `9eae960` and today, and both digests are
named. Ruby on discourse stays `unverified`.

## Where each carrier holds it

| Carrier | What it holds |
| --- | --- |
| `report.json` | the whole block and every measurement row, with `source.digests` on every entry |
| `report.html` | the state and the reason beside each number in the strip, one table of the entries, and one of the capability numbers. An unverified number is printed as "not printed" with the reason where the value would be |
| `files.csv`, `dependencies.csv`, `risks.csv` | `provenance_id` and `provenance_state` on every row |
| the ledger's CSV, JSON and SARIF | `provenance_id`, `provenance_state`, `provenance_reason`; SARIF carries them under `properties` |
| `export json` | schema `blackbox.export/v2`: the block, the rows, and `capability_measurements` |

A ledger item cannot reference an entry yet: the scan tables record neither the
engine commit nor the tree manifest, so every item is `unverified` with
`scan_provenance_not_recorded`. That is a gap this contract found rather than
created, and recording those two facts per scan is what closes it.

## The four locks

| Lock | Test |
| --- | --- |
| a number without provenance fails | `test_a_number_without_provenance_fails`, `test_the_writers_refuse_a_report_whose_numbers_do_not_resolve` |
| an `unverified` entry that carries a current value fails | `test_an_unverified_entry_that_carries_a_current_value_fails` |
| a carried number with no commit drops to `unverified` | `test_a_carried_number_with_no_commit_drops_to_unverified`, `test_the_first_example_is_ruby_on_discourse` |
| a dirty tree whose manifest hash differs from its commit is caught | `test_a_dirty_tree_whose_manifest_differs_from_its_commit_is_caught` |
| an engine commit that moved without moving the analyser does not invalidate a number | `test_the_engine_commit_moving_does_not_invalidate_an_unchanged_analyser` |
| an analyser that moved does invalidate it, and both digests are named | `test_a_changed_analyser_makes_the_record_stale_and_names_both_digests` |

## What this does not do

- It does not verify a corpus. Checking that an outside tree still has the commit
  a record names is a network read, and the report is written offline. What the
  block states is what the record says, and a corpus that moved is a newer record.
- It does not compare analyser digests across algorithms: a digest recorded
  under one scheme is never compared with another, because the algorithm is part
  of what the number means.
- It does not make the ledger's items measured, for the reason above.
- It does not decide what a number is worth. It says what it rests on, which is
  the question a reader has before they decide whether to trust it.
