# Owner facts: six things the code cannot know

Business impact needs facts that live outside the repository: how many people use
a screen, what happens to their work when it is down, which obligations depend on
a table, what an hour of downtime costs, whether there is a deadline, and how
long an outage may last. The analysis asks for each one by name, leaves the value
empty, and reports **NOT PROVIDED** until the owner answers.

## The six, and which half is whose

| # | Fact | Class | Established by |
| --- | --- | --- | --- |
| 1 | how many people use a screen each day | commercial | owner only |
| 2 | what happens to their work when it is unavailable | commercial | owner only |
| 3a | which code depends on a table | technical | the analysis, from the whole tree |
| 3b | which obligations outside the code depend on it | regulatory | owner only |
| 4 | what an hour of unavailability costs | commercial | owner only |
| 5 | a deadline that must not be missed | regulatory | owner only |
| 6 | how long it may be unavailable | commercial | owner only |

Fact 3 is two facts wearing one sentence, and they are kept apart on purpose: the
tree can prove that `Modules/modReports.bas` names `SalesLines`, and it cannot
prove that a tax filing depends on that table. The first is reported as proven,
with the files named; the second stays a question.

## The rules the store enforces

- **An answer belongs to one project.** It is stored against the project's
  identity, a hash of its resolved path, and a lookup never falls back to another
  project's answer.
- **Copying needs an explicit act.** `blackbox facts copy --confirm` is the only
  way an answer moves between projects, and the copy records where it came from,
  so a reader can see that this answer was carried rather than measured here.
- **An answer carries its source and its date.** A record without a source is
  refused: without one it is a guess with a date on it.
- **An empty value is refused.** A missing answer stays missing; it is never
  stored as zero, an empty string or an estimate, and no figure in the report is
  derived from a missing one.
- **The report shows the provenance.** Each provided answer is printed with its
  value, its class, its source and when it was recorded; each unanswered one is
  printed as NOT PROVIDED with the question in full.

## Using it

```
blackbox facts record --project /path/to/project \
  --fact tolerable_downtime --value "2 hours" \
  --source "owner, kickoff meeting 2026-12-21"

blackbox facts list --project /path/to/project

blackbox /path/to/project --out /tmp/out --facts ~/.blackbox/owner_facts.json
```

A run reads the store only when it is named with `--facts` or the default store
already exists, and it prints which store it read and how many answers it found
for this project. A report therefore never depends on ambient state without
saying so.

## What it does not do

It does not estimate, interpolate or default any of the six. A risk whose facts
are unanswered is reported with `NOT PROVIDED` beside every question, and the
impact level is decided from what the analysis proved, never from an assumed
answer.

## Known limitation: the store has no locking

The store is a plain JSON file. Two runs that record facts at the same moment can
overwrite each other's write, because nothing coordinates them. This is recorded
rather than fixed: it is a small window on a file that is written rarely, and a
lock would be a new failure mode of its own. A run that reads facts is unaffected;
only two simultaneous writes are at risk.
