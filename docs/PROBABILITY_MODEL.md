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

## Confidence in the estimate

Confidence is separate from probability and never rises because the number of
findings rose.

    confidence = clamp(0.35 + 0.12 x known - 0.10 if reachability unproven, 0.30, 0.85)

`known` counts the facts the estimate actually rests on: the statement was read
(always 1), a path was found, more than one independent context exists, and the
value is not a placeholder. Unproven reachability - no path found in a graph that
cannot see every caller - takes 0.10 off, because the estimate then rests on an
absence rather than on evidence.

## Renaming invariance

File names are metadata for traceability, never evidence. Renaming a project and
every file in it, with its .vbp rewritten, must leave the context partition, the
independence score, the probability and the confidence identical row by row. The
suite asserts that, including the intermediate values, so a name that found its
way into the computation would fail the test rather than pass quietly.
