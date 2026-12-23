# Whether a recorded value is ever read

`blackbox consume <path> --key <key>` answers one question: where is this
mapping key written, and does any code that is not a test read it from the
result.

```
Key: suppressed
Verdict: recorded, read only by tests
Writers: 11 in 2 functions
Readers traced to a writer: 18
  outside tests: 0
  in tests: 18
```

On `curated-arsenal` at `9e833da`, `suppressed` is written in 11 places, all in
`engine/class_filter.py` (`decide` at :149 and `_decide` at :175, :188, :202,
:213, :225, :237, :250, :255, :265, :275). Every traced read of it is in
`tests/test_class_filter.py:46`. The run path - `app.py` and the rest of
`engine/` - reads `decision`, `classes`, `quote`, `coverage` and `reason`, and
never `suppressed`. So the decision says "that part is suppressed and the rest is
reported", and nothing in the run path drops the suppressed part.

That is the answer to "does a recorded suppression actually suppress?" as far as
the tree can say it: it is recorded, it is tested, and it is not consumed by the
code that reports.

## What it does not establish

- One hop. A value handed to another function is not followed, so a reader
  reached through a parameter is not counted.
- A mapping built outside a dict literal (`dict()`, a comprehension, a dataclass)
  is not a writer here.
- The verdict is about this key of this producer's result. It does not prove the
  behaviour is honoured somewhere else; it proves that nothing in this tree reads
  the record that would honour it.
