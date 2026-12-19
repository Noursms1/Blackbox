# The probability model

Every finding carries an estimated probability that the problem it names is real
and would bite, a confidence in that estimate, and the basis for both. This file
is the model, written so a reader can check the arithmetic and argue with one
component rather than the total.

Nothing here changes a severity or a priority band. The band is decided by the
four-condition test in the priority layer, and probability never enters it.

## The equation

    probability = clamp(0.45 + C + P + I + H, 0.05, 0.95)

| Symbol | Component | Value | Bound |
| --- | --- | --- | --- |
| - | starting point, no information | 0.45 | fixed |
| C | the construct is visible in the statement | +0.30 | 0.00 to +0.30 |
| C | the statement is the file's own format declaration | +0.20 | 0.00 to +0.20 |
| C | the statement shows no construct that proves the problem | 0.00 | - |
| P | a path from a screen or the startup path reaches the file | +0.12 | 0.00 or +0.12 |
| I | one further independent context | +0.05 | 0.00, +0.05 or +0.08 |
| I | two or more further independent contexts | +0.08 | - |
| H | the cited value reads as a placeholder | -0.25 | -0.25 or 0.00 |

Ceiling 0.95, floor 0.05. The ceiling is reachable only when every component is
present: 0.45 + 0.30 + 0.12 + 0.08 = 0.95. No single component, and no
combination that leaves out the independent contexts, reaches it, so the score
cannot saturate before every component has been counted.

## What each component reads, and what it must not read

| Component | Evidence it reads | What it must not read |
| --- | --- | --- |
| C | the statement's own text: a credential assignment, a value the user controls concatenated into a statement, a call into the old runtime or COM object, or the file's format declaration | the finding's title, its rule, or its category |
| P | whether the analysed dependency graph contains a path from a screen or the startup path to the file | how many paths, how long they are, or what the file is called |
| I | how many contexts, beyond the cited occurrence's own, the other occurrences occupy. A context is the screen or startup path that reaches the file, the procedure the construct sits in, and the construct's shape | file names, the raw number of occurrences, or the same context counted again |
| H | whether the cited value matches a placeholder form | the length of the value or the rule that found it |

## Why the independence count excludes the cited occurrence

The path component and the screen component of a context both come from the same
dependency edges. Counting the cited occurrence's own context again as
independence would charge one edge twice: once as "the file is reachable" and
once as "there is a context here". So the independence component counts only the
contexts beyond the cited one, and the basis line says how many that is.

## Derivation chain, signal by signal

Each signal is traced to what produces it, and classified as independent or
derived. Nothing is summed twice.

| Signal | Reads | Produced by | Class |
| --- | --- | --- | --- |
| C, construct | the statement's text at the cited finding | the statement joiner over the file's text | independent |
| H, placeholder | the value inside the same statement | the same text, one reading | derived from C's source, never summed with C: a placeholder holds C at 0.00 and contributes -0.25, so one line yields one weight |
| P, path | whether the dependency graph reaches the file | the extractor's edges: .vbp entries, symbol references, .Show | independent |
| I, independence | the contexts of the *other* occurrences | screen from the same graph edges as P; procedure and shape from the same text as C, but about different occurrences | derived in kind, independent in proposition: it is about other occurrences, so it cannot repeat P or C, which are about the cited one |
| confidence | the same facts as C, P, I and H | - | derived: it measures how much support the estimate has, not how likely the problem is |

The one place where the sources truly collide is the screen: the same edge that
makes P true also gives a context its screen. The cited occurrence's own context
is therefore excluded from I, and I counts only the contexts beyond it. The same
edge is priced once.

## Confidence in the estimate

Confidence counts the independent facts the estimate rests on. It never rises
because the number of findings rose, and a missing fact simply does not count.

    support = the statement was read
            + a path from a screen or the startup path reaches the file
            + at least one further independent context carries the construct
            + the cited value does not read as a placeholder

    confidence = clamp(0.35 + 0.12 x len(support), 0.30, 0.85)

There is no separate penalty for unproven reachability. The missing path is
already absent from the support count; subtracting for it a second time would
charge the same absence twice. That is why the five rows whose files have no
path in the graph regained 0.10 when this was corrected, rather than keeping a
penalty the evidence did not justify.

Removing a duplicate representation therefore never lowers confidence: if the
same fact arrives twice, the second copy adds nothing, and if it is removed the
first copy still counts. The suite asserts this by counting one occurrence twice
and requiring the confidence to be unchanged.

## Renaming invariance

File names are metadata for traceability, never evidence. Renaming a project and
every file in it, with its .vbp rewritten, must leave the context partition, the
independence score, the probability and the confidence identical row by row. The
suite asserts that, including the intermediate values, so a name that found its
way into the computation would fail the test rather than pass quietly.
