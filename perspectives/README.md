# Perspective records

One JSON record per reviewer, loaded by a run with `--perspective <this dir>`.

A record holds the questions a kind of reviewer asks of a verdict, the mental
models that decide what that reviewer looks for, the heuristics that decide what
it reads first, what it refuses to accept as an answer, and the boundaries of
what the record cannot do. It holds **no conclusions**: a field that would assert
something about the client's tree is refused when the record is loaded.

A question that would conclude something must name the rows its sentence rests
on (`rests_on`). The run prints the sentence only beside those rows, and withholds
it with a named refusal when they are not in the run.

`docs/PERSPECTIVE.md` is the contract: the schema, the signals, the protocol, the
three locks that hold the rule, and the limits.

| Record | Who it is for |
| --- | --- |
| `security-reviewer.json` | a reviewer reading for where a value from outside the process reaches something that acts |
| `vb6-maintainer.json` | the maintainer of a legacy VB6 tree, reading for what will not run on the machine it is installed on |
| `compliance-reviewer.json` | a reviewer reading for what has to be declared |

These three are written for this repository from the description of the reviewer,
not from an interview or a person's published work, and each record says so in
`distilled_from.note`. A record that claims a person as its source without saying
what it was distilled from is refused at load.
