# Skills: answered questions, and who answered them

One JSON record per skill, `INDEX.md` generated from them by
`scripts/skills_index.py`. The registry ships with the engine because Arsenal
reads these records rather than keeping a second copy.

A record carries:

- `id`
- `question`: the question as it will be asked again, phrased so that a wrong
  answer fails visibly
- `answer`
- `evidence`: the file, the line, and the rule or sentence that decides it
- `answered_by`: `{source: engine|hand-read|none, version, run, commit}`; `source`
  is the field that keeps this honest. A hand read is recorded as a hand read,
  and when the engine later derives it the record gains `upgraded_from`
- `cannot_answer`: what this record does not settle, so a partial answer is not
  read as a complete one
- `checked_by`: the test, command or answer key that fails if the answer goes
  wrong. A record whose wrongness nothing would catch is a note, not a skill.
- `method`: `static`, `run`, or absent. An engine answer says which, because a
  static answer proves what the code can reach and cannot prove what happens at
  run time. `method_limits` states what the method cannot establish.
- `owner` and `review_by`: who owns the follow-up and the date it is reviewed.
  Without them the date on a record is an archive, not a follow-up.
- `revisit_when`: the one thing that would make the record worth revisiting - a
  capability that lands, or a question that recurs.

## A record is pinned to a tree

Every record carries a `tree` block:

```
"tree": {
  "repository": "Noursms1/curated-arsenal",
  "commit": "74fd4a8",
  "is_current_main": true,
  "checked_at": "2026-12-24",
  "note": "..."            // required when is_current_main is false
}
```

An answer is true of the tree it was measured on and of nothing else. A record
whose `is_current_main` is false says so in the record, names the commit it was
measured on, and names current main at the time of the check, so a reader does
not have to notice a stale number for themselves. Re-measuring means re-running
the command in `answered_by.run` and updating the answer, the numbers and the
tree together; a record that has not been re-measured keeps its old tree and its
note.
