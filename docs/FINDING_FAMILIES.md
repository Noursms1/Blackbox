# Three families, and what each one needs before it reports

A bare `&`, `/` or `ROUND` is not a finding. Each family below is reported only
when the source of a value, the operation it takes part in and the result are
all on the same path, and the finding carries the lines that show it. Where the
path cannot be shown, nothing is reported.

Every finding keeps its `file`, `line` and `excerpt`, and the risk register
carries the rest of the path in the evidence item's `trace` (one entry per role)
and its `claim` (one sentence, the limit of what is proven).

## SQL built from a value and used as a statement

Reported when a string built by concatenation contains a SQL verb or a
predicate (`Column = '`) and at least one joined value, and one of these is
true:

| Path | Claim | Confidence |
| --- | --- | --- |
| a value from a request, control or parse call reaches a query call | "a value from outside the program reaches a query call" | 0.85 |
| the value is in the statement and a query call uses the statement | "a value from outside the program reaches a query call in the statement on this line" | 0.85 |
| a statement is built and no query call is found in the file | "...no query call in this file was found for it" | 0.7 |
| a statement built from a parameter is returned to the caller | "...the query that consumes it is outside this file" | 0.6 |
| a statement reaches a query call, origin unknown | "...the origin of the values was not established" | 0.6 |

Not reported: a parameterised statement (`?` placeholders, `Parameters.Append`,
`CreateParameter`), a static statement with nothing joined into it, and a
concatenation that carries no SQL fragment (a message being printed, for
example).

## Division by a value with no zero check

Reported when the divisor is a variable and no test of that variable against
zero appears between the start of the procedure and the division. The claim
names the divisor and the line range that was searched, so the reader can see
what was checked.

Not reported: a divisor that is a literal; a division under a guard
(`If revenue <> 0`, `IF WS-REVENUE NOT = ZERO`, `if (d)`, `IIF(d = 0, ...)`); a
line that only prints the result.

The finding says a zero would reach the division. It does not claim the program
crashes: nothing was executed.

## Rounding applied before a further calculation

Reported when a value is assigned from `ROUND(expr, scale)` and a later
arithmetic line in the same procedure consumes it. The trace holds both lines
in order, and the consequence states that the later calculation was made from
the rounded value rather than the exact one. The size of the difference depends
on the values and is not asserted.

Not reported: a rounded value that is only displayed, and a `ROUND` whose result
is not used in further arithmetic.
