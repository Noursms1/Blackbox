# The reviewer's perspective: a record of questions, never of answers

A verdict is read by somebody, and who reads it decides what has to be asked
before it is worth reading. A sceptical security reviewer asks where a value
from outside the process reaches something that acts. The maintainer of a legacy
VB6 tree asks what will not run on the machine the application is installed on.
A compliance reviewer asks what the tree holds that has to be declared. Those are
three sets of questions about one tree, and none of them is a different reading
of the code.

This layer lets a run load one of those sets as a **perspective record**. The
record adds questions to the run. It never adds a conclusion.

## The rule, and where it is enforced

> A perspective may shape what the judge looks for and how it asks. It may never
> assert a fact the run does not hold. A conclusion that would be printed with no
> line behind it is withheld, and the run records a refusal naming the
> perspective, the question, and the evidence that was missing.

The rule is three locks in `blackbox/perspective.py`, not three sentences in this
document:

1. **A record cannot carry a conclusion.** A field named `verdict`, `conclusion`,
   `claim`, `finding`, `answer` or any of their plurals is refused when the
   record is loaded, with the field named. A sentence that asserts something
   about the client's tree is the judge's to state, and the judge states it with a
   line.
2. **A conclusion must name the rows it rests on.** A question that carries
   `concludes` must carry `rests_on`, a selector for the rows the sentence
   rests on. A record that concludes without one does not load. This is the lock
   that stops a citation being decorative: the conclusion is printed beside the
   rows the record named, never beside a row that merely shares a signal with
   the question. A conclusion whose named rows are absent from the run is
   refused.
3. **`check` holds the finished section.** A conclusion or an answered panel
   without a source that resolves to a file and a line is refused; a question
   that both refused and concluded is refused; a refusal that does not say what
   was missing is refused. `review` calls `check` before it returns, so a caller
   cannot produce a section that skips it.

A refusal is not a weaker answer. It is the answer this layer is allowed to give
when the record would otherwise speak for the code, and it is the shape the
owner will test first.

### What these locks do not do

The locks are formal, and the limit is worth stating in the paper rather than
leaving to a reader to find:

- The field check is a check on names. It refuses `verdict`, `conclusion`,
  `claim`, `finding` and `answer`. It does not read the wording of a question,
  and a question can carry a judgement inside its own phrasing without any of
  those fields - *does this tree leak credentials?* presupposes one, and the
  presupposition is the leak.
- The `rests_on` lock binds only the questions that declare `concludes`. A
  record that declares no conclusion is never asked to name what it rests on,
  and its questions are still printed for a reader to act on.
- `check` proves a conclusion sits beside a located row. It cannot prove the
  sentence is a fair reading of that row.

So what the locks buy is this, and it is worth having: leaking a judgement
through a record now takes a deliberate shape - a named field, or a question
worded to presuppose its answer - and that shape is visible to anyone reading
the record. The cost of leaking one is raised and the attempt is made visible.
The layer does not make a perspective incapable of leaking a judgement, and no
sentence in this repository should say that it does.

## The record

One JSON document per perspective, in `perspectives/` or any directory a run is
pointed at. The shipped records are `security-reviewer`, `vb6-maintainer` and
`compliance-reviewer`.

| Field | What it holds |
| --- | --- |
| `schema` | `blackbox.perspective.v1` |
| `id` | a slug; two records may not share one, because a question's provenance is its id |
| `title`, `summary` | who this reviewer is, in one line |
| `distilled_from` | `source`, `date` and `note`: what the record was written from. A distillation that does not say what it was distilled from is a claim about a person with nothing behind it |
| `applies_to` | the stacks, categories and languages it is usually for. Informational: a question is asked by its `when` signals, not by this block |
| `mental_models` | `name`, `model`, `asks`: how this reviewer decides what is worth looking at |
| `heuristics` | `id`, `when`, `then`: what it reads first, and why |
| `refuses_to_accept` | the answers this reviewer will not take, e.g. "a sanitizer that is named but whose line is not shown" |
| `questions` | what the run is asked, in the shape below |
| `boundaries` | what this distillation cannot do. Required, and not decoration: a perspective with no boundary is a claim to know more than a record of questions can |
| `owner`, `review_by` | who owns the record and the date it is reviewed |

### A question

```json
{
  "id": "a-value-reaches-a-statement",
  "ask": "Which value built outside a statement is used as that statement?",
  "when": ["category:security"],
  "rows":     {"sections": ["findings", "risks"], "match": ["category:security"]},
  "rests_on": {"sections": ["findings"], "match": ["category:security"], "title_contains": ["SQL"]},
  "concludes": "A value that is not written in the statement is used as the statement in this tree, and the report records where."
}
```

- **`when`** decides whether the question is asked at all. It is a list of
  signals, and the question is asked when this run records **any** of them. A
  question whose signals the run does not record is listed as *not asked*, with
  the signals it wanted, so a silent perspective is visible rather than absent.
- **`rows`** is optional and names the rows that answer the question. With no
  `rows`, the question is a question **for the reader**: the record is saying
  what a reader of this report should check, it asserts nothing, and it is
  printed as *not answered*.
- **`rests_on`** is required exactly when `concludes` is present, and refused
  when it is not. It names the rows the sentence rests on. Those rows must be in
  the run and must locate a file and a line, or the question is refused.
- **`concludes`** is the sentence the record would state if the rows are there.
  It is printed only beside those rows, with the row quoted as its evidence.

A selector is `{"sections": [...], "match": [...], "match_mode": "all"|"any",
"title_contains": [...]}`. `sections` is `findings` or `risks` — the two
sections of the report that carry a file and a line per row. `title_contains` is
how a record names the fact it means, rather than the nearest row that happens
to share a signal with it.

### A signal

`kind:value`, and the kinds are the facts this run measures:

| Signal | Read against |
| --- | --- |
| `language:Visual Basic 6 Form` | the languages the inventory recorded |
| `stack:vb6` | a label over those language names (`vb6`, `plsql`, `cobol`, `delphi`, `classic-asp`, `csharp`, `java`), matched by substring |
| `category:security` | the category a finding carries |
| `severity:high` | the severity a finding or risk carries |

A kind that is not one of these is refused when the record is loaded, so a
record cannot invent a fact about a run that nothing measures. A stack is a
label over language names and nothing more: nothing in this layer reads the code
again to decide what a tree is.

## The protocol: when a perspective is invoked

1. The run is given a record or a directory of records with `--perspective`.
2. Every record is validated before the analysis starts. A record that does not
   validate stops the run with the field named: a perspective the engine
   half-understands would ask questions in a shape nobody wrote.
3. After the numbers are settled, each question is asked when this run records
   one of its `when` signals. The matched signals are printed as `because`, so a
   reader can see what made the question apply.
4. A question whose rows are found is answered with the numbered sources the
   answer layer uses, so a reader compares the two sections by number.
5. A question whose `rests_on` rows are not in the run is refused: the sentence
   is withheld and `missing` names the selector, the sections searched, how many
   rows matched and how many of them located a line.
6. A run refused at a run budget asks nothing: every question is *not answered*
   with the budget named, because a count of a tree the run did not finish
   reading is not a fact about the tree.

## What it changes about a verdict, and what it does not

**Changes:** what is asked, in what order it is read, and what a reader is told
to check. The section lists, per perspective, the questions it asked, the
signals that made them apply, the lines each answer cites, and the questions it
refused and why.

**Does not change:** the verdict, the findings, the risks, the priorities, the
probability view, the criteria status, or the answer panels. The perspective
section neither adds a row to the report nor removes one. A refusal here is a
refusal to print a perspective's conclusion; it is not the run's verdict, and
the report's own verdict is untouched by it.

**Does not do:** it cannot decide whether anything it points at matters. A
security perspective points at the line where a value reaches a use; whether
that is exploitable needs a runtime, and this engine never runs the client's
code. A compliance perspective cannot classify data: whether a field holds
personal data is the owner's answer, recorded as the owner's.

## Running it

    python -m blackbox <tree> --out <dir> --perspective perspectives

The section is in `report.json` under `perspective_review`, in the page under
"The reviewer's questions, and what could not be answered", and in the run's
printed summary, where the refusals are printed with the counts rather than
after them.

Off by default. A report from a run with no `--perspective` is unchanged, byte
for byte, which is what `tests/test_v192_the_perspective_asks_and_never_concludes.py`
holds beside the refusal tests.

## The limits, stated

- A perspective is a record of questions, not a model of a person. Nothing here
  asks a model anything at run time: the questions are written down, and the
  engine reads them.
- The record's questions are only as good as its selectors. A selector that
  names a category this engine never emits will refuse on every tree, and the
  refusal will say so; that is a gap in the record or in the engine, and the
  section does not hide which.
- A perspective that no run invokes is listed as not invoked. It is not an
  error, and it is not a pass.
