# Business impact: three classes, never mixed

Every risk in the report carries a business impact answer, and that answer is
split into three classes that a reader can tell apart without reading code.

## The classes

| Class | What it holds | What it must carry | What it may never do |
| --- | --- | --- | --- |
| Proven | statements about what the analysis read: which files carry the risk, how many screens reach them, how many tables are read or written, whether the files sit on the startup path | the reference that proves it: the dependency graph, the project file's startup screen, the table names in the source | claim anything about the business |
| Inferred | the impact level, and the consequence that follows from the proven facts | the facts the inference rests on | be written as a fact |
| Unknown | cost, tolerable downtime, usage of each affected screen, the reports that depend on each affected table | the question, stated in full, with the value left empty | be filled from the code, estimated, or left blank without a question |

The three are separate fields in the report (`proven`, `inferred_from`,
`owner`), not one sentence with a qualifier. The risk table shows one line per
class; the risk block shows each class as its own list.

The owner's class holds rows from three sources, and the report prints each under
its own heading: **Established by the analysis** for the technical half of the
table fact, which the tree proves; **Attested by the owner** for a fact recorded
with its source and date; and **Unknown until the owner answers** for a question
nobody has answered. One heading over all three was false of whichever kind it
did not name. A heading with no rows is not printed. An attested row keeps its
class beside the source, because the class says what kind of fact it is and the
source says who stands behind it, and it is labelled `owner-attested` so it is
never read as something the analysis proved. The row's `established_by` field
says which of the two established it (`owner` or `analysis`), so the label is
never inferred from an empty date.

## The wording rules

1. An inference is never presented as a fact. The inferred list says what was
   inferred and names the facts it rests on.
2. No money figure is written without data. Cost stays empty.
3. No downtime is estimated without a basis. Tolerable downtime stays empty.
4. Proven, inferred and unknown are always distinguishable, in the table, in the
   block, and in the JSON.
5. Every impact line is tied to a piece of evidence: a file, a count with its
   graph, or a project-file fact.
6. A heading is true of the rows beneath it. A fact the analysis established, or
   one the owner attested, is never printed under a heading that says it is
   unknown, and an inference is never printed as though the owner had attested it.

## What "proven" means here, and what it does not

Proven means the analysis read it: the graph has an edge, the project file names
a startup screen, the table name appears in the affected file's source. It does
not mean the code runs. A path in the graph is not proof that the path is always
taken, and the inferred consequence says so in its own basis line. This is the
same limit the probability model states: absence of a path is not evidence that
code is unreachable, and presence of a path is not evidence that it executes.

## What counts as a screen reaching a file

A screen reaches an affected file when a path in the dependency graph leads from
the screen to a file that carries the finding. Three rules follow, and the report
states each of them in its own words:

- the screen itself is never a destination. A screen that is one of the affected
  files has not been reached by anything, and counting it would turn "this file
  is a screen" into "a screen reaches this file", which is the claim rather than
  the evidence for it. Those screens are named in the proven line as excluded,
  so a reader sees which ones and why they do not count;
- the path is printed with the claim, so "1 of 4 screens reach a file other than
  themselves" can be checked edge by edge instead of taken on trust;
- the startup screen is its own fact. If the affected files include the startup
  screen, the risk sits in the code that runs when the system starts, and the
  report says that instead of claiming a path reaches it. `startup_path` stays
  false in that case, because no path was walked.

Impact keeps its own evidence bar and is not derived from a finding's claim: a
finding can have reachability and no established business impact, and a risk can
have business impact that no finding's probability speaks to. The two are
reported side by side and neither stands in for the other.

## Why cost and time stay empty

The code cannot know what an hour of downtime costs, how many people use a
screen, or what deadline the system must meet. Those are facts only the owner
holds. The report asks for each one by name and leaves the value empty, so a
reader never mistakes an estimate for a measurement.

## Where it appears

- `report.json`: `risks[].business_impact.proven`, `.inferred_from`, `.owner`,
  `.level_class`, `.level_basis`, plus `.cost` and `.time`, which state that the
  figure is not derivable and needs the owner's answer. Each `.owner` row carries
  `fact`, `class`, `subject`, `status` (`provided` or `NOT PROVIDED`),
  `established_by` (`owner`, `analysis`, or empty when nothing is known),
  `value`, `source`, `recorded_at` and the `project` the answer belongs to; see
  `docs/OWNER_FACTS.md` for the six facts and the rules the store enforces.
- `report.html`: the risk table's "Business impact" column, one line per class,
  and the "Business impact, in three classes" block inside each risk.
- `owner_facts_needed`: the deduplicated list of owner questions across all
  risks.
