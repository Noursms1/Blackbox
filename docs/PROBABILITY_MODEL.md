# The probability model

Status: PARTIAL. The model separates structure, reachability, execution and
occurrence, and it can only reach a probability of execution where something
shows the path is used. No trace and no log are collected, so a theoretical path
never becomes an execution probability without evidence. Every report carries a
criterion-status block that states this on the artefact itself.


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

## Statement joining, per language

The construct component reads the statement the finding sits in, not the single
line it cites. A statement that spans lines is joined by the rule of the language
it was written in:

| Rule | Languages | How the join is decided |
| --- | --- | --- |
| trailing underscore, or an open bracket | Visual Basic 6 module, form, class and control, VB6 project files, Classic ASP, VBScript | the line ends with `_`, or leaves a bracket open |
| trailing backslash, or an open bracket | Python, Java, JavaScript, TypeScript, PHP, C#, C, C++ | the line ends with `\\`, or leaves `(`, `[` or `{` open, with comments and quoted strings removed first |
| none | every other language the tool reads | the statement is the cited line |

A language with no rule is not guessed at: the basis says "statement: not read"
and names the cited line, so the report never implies a join it did not do. A
comment in Python starts with `#`, in VB6 with an apostrophe, so the comment rule
is per language too: reading a Python string as a comment would drop the very
line the finding is on.

Before this was fixed, the joiner ran on VB6 text only while the basis called
every language's cited line a "statement", and the occurrence shape - one of the
three dimensions of context identity - was computed for VB6 occurrences alone.
Reading the statement for every language moves estimates, and that is the point:
the numbers were built on less evidence than the report claimed. The change and
its measured effect are recorded in `CHANGELOG.md`.

## Renaming invariance

File names are metadata for traceability, never evidence. Renaming a project and
every file in it, with its .vbp rewritten, must leave the context partition, the
independence score, the probability and the confidence identical row by row. The
suite asserts that, including the intermediate values, so a name that found its
way into the computation would fail the test rather than pass quietly.

## Every weight, and what it is

No weight enters the equation without a definition of its source and its
function. This table is the audit trail: what each number is, what it reads, what
it does, and whether the same evidence is already counted somewhere else.

| Name | Value | Type | Source, and how it is proven | Function | Already counted elsewhere? |
| --- | --- | --- | --- | --- | --- |
| Prior floor | 0.45 | floor | no data at all; it is the point an estimate starts from | keeps an unproven finding from being reported as impossible | not evidence, so it is outside the evidence chain and appears in the basis as a floor |
| Construct visible | +0.30 | evidence | the joined statement's text, read by the construct reader: a credential assignment, a value the user controls concatenated into a statement, or a call into the old runtime or COM object | the problem is present in the code, not inferred | shares its text with the placeholder signal, which suppresses this weight instead of adding to it; shares its text with the shape component of context identity, which groups occurrences but carries no weight |
| Format declaration | +0.20 | evidence | the same reader, when the line is the file's own declaration (VERSION, Type=Exe, Begin VB.) | the file's format is proven, but not that behaviour depends on the runtime | same text as above; it is the weaker of the two construct readings, never both |
| Path found | +0.12 | evidence | the dependency graph: .vbp entries, symbol references to declared procedures, variables, types and forms, and .Show calls | raises **reachability** only; it never raises the probability of execution | the same edges give a context its screen, so the cited occurrence's own context is excluded from independence |
| Execution evidence: startup path | +0.12 | evidence | the path starts at the startup screen | the code runs when the system launches | not counted as recurrence; the two are separate classes |
| Execution evidence: screen call | +0.08 | evidence | the path starts at a screen the user can open and call from | the code runs if that screen is used | same; weaker than the startup path because it is conditional |
| Independent contexts (occurrence) | +0.05 (one) / +0.08 (two or more) | evidence | the contexts of the other occurrences: screen from the graph, procedure and shape from the text | the construct recurs where a different entry point, procedure or construct shape carries it | derived in kind from the path and construct sources, but about different occurrences, so it states a different fact; the cited occurrence's context is never counted here |
| Placeholder value | -0.25 | evidence | the value inside the same statement, matched against placeholder forms | the value may not be live, so the problem may not exist | same text as the construct reading, and it holds that reading at zero rather than being summed with it |
| Confidence floor | 0.35 | floor | no data; the minimum confidence for an estimate with one support factor | keeps confidence from reaching zero when a single fact is known | not evidence; it is outside the support count |
| Confidence per support factor | +0.12 | evidence-derived | the independent facts counted: statement read, path found, at least one further context, value not a placeholder | says how much the estimate rests on, not how likely the problem is | reads the same facts as the probability components, on purpose: probability answers "how likely", confidence answers "on how much" |
| Ceiling and floor | 0.95 / 0.05 | bound | - | keeps an estimate inside the range an estimate can honestly occupy | not a weight |

Two rules follow from the table and are enforced in the code and the tests:

- one evidence node is evaluated once, however many rules point at it: findings
  that cite the same file, statement range and statement text share one
  evaluation, one rule is primary, the others are recorded as derived from it and
  carry no independent weight;
- no fact is counted twice: a fact that arrives through two representations is
  counted in one place and left out of the other, and a missing fact simply does
  not count rather than being subtracted again.

## Evidence nodes, and what a total means

Two findings can cite the same line. When they do, they are looking at one piece
of evidence, and pricing that evidence twice inflates the total by the price of
one of them without adding a fact.

The identity of a piece of evidence is its file, its line range and the
statement at it, hashed into one id. Every finding that cites it points at the
same node:

```
evidence_identity = sha1(file | start-end | statement_text)[:12]
finding  ->  (evidence_id, rule_id, role, derived_from)
```

- One node is evaluated once. The estimate (probability, confidence, basis) is
  the node's, and every finding on it shows the same estimate.
- One finding on a node is `primary`, and the others are `derived`, recording
  the finding they derive from. A derived finding states no fact the primary
  does not; it is a second rule reading the same statement.
- The node is priced at its strongest member: `node_score = max(own_score)`
  over the findings on it, where `own_score` is severity x exposure x centrality
  x the node's probability at that finding's own severity. Severity is per rule,
  so the credential rule and the provider rule keep their own severity; what
  they share is the probability, because they share the evidence.

The totals in the report are:

| Field | Meaning |
| --- | --- |
| `total_proposed_score` | the sum of node scores: every independent piece of evidence counted once. This is the total the report states. |
| `total_if_each_finding_counted_separately` | the sum of the findings' own scores. This is what the score would be if a shared line were priced once per rule. It is reported next to the other total so the difference can be seen, and it is not the report's total. |

The two differ by exactly the derived findings' own scores: 282.52 against
266.86 on the sample project, where one line carries two rules.

### The delta rule

The test is what happens when a piece of evidence is taken away, and it is
checked in `tests/test_v104_evidence_nodes.py`:

- removing a **node** lowers the total by exactly that node's score, never by the
  sum of the weights of the rules that cite it;
- removing a **derived finding** lowers the total by 0.00, because the node and
  its evaluation stay;
- removing the **primary finding** lowers the total by the node score minus the
  strongest remaining member's own score, because the node is then priced at
  that member instead;
- `marginal_contribution` is that per-finding delta. It is a diagnostic, not an
  addend: the marginals of a node's members do not sum to the node's price, so
  no total is built by adding them.

## Four claims, kept apart

A number is only as good as the question it answers. The model answers four
different questions and says which one each row reports.

| Class | The question | What it rests on | Where it appears |
| --- | --- | --- | --- |
| structure | does a path exist in the analysed graph at all? | an inbound edge from any file, including the project file | `structure.path_exists`, `structure.linked_from` |
| reachability | does a path from an entry point reach the file? | a walk from a screen or the startup screen | `reachability`, `reachability_established`, `structure.entry_path` |
| execution | is there evidence the path is taken? | the path starts at the startup screen (unconditional), or at a screen the user can open and call from (conditional), or a runtime observation, which this tool does not collect | `claim`, `execution`, `structure.entry_kind` |
| occurrence | is there evidence it happens or recurs? | occurrences of the same construct in independent contexts | `occurrence` |

`claim` on every row says what the number rests on, and is one of `execution`,
`structure` (a path exists in the graph but no entry point reaches it) or `none`
(no path was found at all, which is unproven rather than disproved). Reachability
is reported beside it as its own fact, `reachability_established` with the entry
path. The report prints the claim next to the number: "execution, startup path",
"execution, screen call", "structure only: linked, but no entry point reaches
it", "no path found: unproven, not disproved".

### What each class may move

- A path in the graph raises **reachability**, never the probability of
  execution. A path in the structure is not a path taken.
- Execution evidence is the only thing that raises the probability of
  execution above the reachability baseline: +0.12 when the path starts at the
  startup screen, +0.08 when it starts at a screen the user can open. The two
  differ because the startup path runs on every launch and a screen call runs
  only if that screen is opened.
- Recurrence raises the probability as its own class, with its own weight
  (+0.05 for one further independent context, +0.08 for two or more), and it is
  never counted twice: the cited occurrence's own context is not counted as
  recurrence of itself.
- When nothing shows the path is taken, the probability of execution equals the
  reachability estimate, and the confidence says it is about reachability, not
  about the code running.

Reachability is computed with the path weight in place of the execution weight,
so it is always at or above the probability of execution, and equal to it
exactly when there is no execution evidence.

### What the model still cannot do

It does not observe the system. There is no trace, no log and no runtime in the
analysis, so the strongest evidence it can hold is that a path starts where the
system starts. Where execution depends on a user opening a screen, the row says
so, and where it depends on a condition the analysis did not read, the row says
that instead of guessing.

## Execution evidence from a trace

Static analysis cannot show that a path is taken. A trace can, and the report
accepts one with `--trace`:

```
python -m blackbox /path/to/project --out /tmp/out --trace run.trace
```

### The format

```
blackbox-trace v1
# a comment, ignored
Modules/modDatabase.bas:12
Forms/frmProducts.frm:49 3
```

- The first non-blank, non-comment line is the header, exactly
  `blackbox-trace v1`.
- Every record is `file:line`, optionally followed by a whole-number count.
- `#` starts a comment; blank lines are ignored.
- Paths are matched against the project as written, or by their tail when the
  trace records an absolute path.

Any run log, access log or profiler trace can be brought into this shape with a
one-line conversion; the parser does not guess at other formats.

### The four states a trace can report

Absence of an event is not evidence that the code did not run. Every line a
finding cites gets one of four answers, and only the first two are scored:

| State | What it means | Scored |
| --- | --- | --- |
| `OBSERVED_EXECUTION` | the trace records an event at or inside the cited range | yes, as 1 |
| `OBSERVED_NOT_EXECUTED` | the mechanism proves it watched that line and no event fired | yes, as 0 |
| `NOT_OBSERVED` | the trace says nothing about this line | no |
| `INSUFFICIENT_COVERAGE` | the trace watched other files, or states its own limits | no |

The second state needs proof, not silence: a mechanism that would have recorded
the line had it run. A line-format trace can never make that claim, so it reports
only `OBSERVED_EXECUTION` or `NOT_OBSERVED`. The calibration harness leaves the
two unscored states out of the arithmetic and counts them by state, so a run that
watched the login flow cannot report the invoice screen as "did not execute".

### The JSON format, and what it records

`blackbox-trace/v2` is a JSON document that carries the run beside the events:

```json
{
  "format": "blackbox-trace/v2",
  "project": {"id": "...", "sha256": "...", "commit": "..."},
  "run": {"id": "...", "timestamp": "...", "entry_point": "...", "command": "..."},
  "coverage": {"watched": ["Modules/", "Forms/"], "complete": true,
               "limits": "only the login flow was exercised"},
  "events": [{"file": "Modules/x.bas", "line": 12, "function": "OpenDatabase",
              "outcome": "executed", "evidence": "debugger breakpoint"}]
}
```

`coverage.watched` is what the mechanism actually watched, `complete` is the claim
that absence would have been recorded, and `limits` is what was not watched. An
event with `outcome: "not_executed"` is an explicit miss and is not a hit.

### What it does, and what it refuses

A finding whose cited statement the trace records is reported as
`execution, observed in the trace`, with the trace path, the line and the file's
sha256 written into the report so the claim can be checked. The probability of
execution is then the same weight as a startup path, because both are evidence
the path is taken; the difference is that one is observed and the other is
inferred from the structure.

A file the parser cannot interpret is refused whole: no header, a record without
a line number, a count that is not a number, an extra column, or a header with no
records. The run stops with the file and the line named, and no report is
written. Half-reading a trace would put an unearned observation into the report,
which is worse than having none.

### What it does to the criterion

With a trace, the likelihood criterion reports what that run proves: met when the
trace records execution for every finding, partial otherwise, with the count of
observed findings and the trace named. Without a trace nothing changes: the
criterion stays partial and the reason says no trace was supplied.

## Calibration: the estimate scored against what was observed

An argument for a weight is not evidence that the weight is right. Calibration is
the separate question: of the findings the model scored at a given level, what
share were observed to execute?

```
blackbox calibrate <project> --trace <file> [--out calibration.json]
blackbox calibrate --manifest corpus/manifest.json [--out calibration.json]
```

The document (`blackbox.calibration.v1`) carries the scored count, the observed
count, the base rate, the Brier score, the same score for a model that always
predicts the base rate, the skill against that baseline, a fixed-band table, and
the sha256 of the project and the trace, so a figure can be tied to the inputs
that produced it. The bands are fixed rather than fitted: a result that moves the
buckets is not a result.

Two limits are stated in the document rather than left to the reader:

- a trace is evidence of one run. A finding absent from the trace was not
  observed to execute, which is not the same as observed not to execute;
- `corpus_kind` says whether the traces were recorded from real runs or written
  to exercise the harness. A synthetic corpus measures the harness.

The acceptance condition is a corpus of traces recorded from real runs, with the
result reproducible from the manifest. Until such a corpus exists the criterion
stays open and the model stays PARTIAL: the harness being built is not the same
as the model being calibrated.
