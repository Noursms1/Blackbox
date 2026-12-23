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
