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

## The wording rules

1. An inference is never presented as a fact. The inferred list says what was
   inferred and names the facts it rests on.
2. No money figure is written without data. Cost stays empty.
3. No downtime is estimated without a basis. Tolerable downtime stays empty.
4. Proven, inferred and unknown are always distinguishable, in the table, in the
   block, and in the JSON.
5. Every impact line is tied to a piece of evidence: a file, a count with its
   graph, or a project-file fact.

## What "proven" means here, and what it does not

Proven means the analysis read it: the graph has an edge, the project file names
a startup screen, the table name appears in the affected file's source. It does
not mean the code runs. A path in the graph is not proof that the path is always
taken, and the inferred consequence says so in its own basis line. This is the
same limit the probability model states: absence of a path is not evidence that
code is unreachable, and presence of a path is not evidence that it executes.

## Why cost and time stay empty

The code cannot know what an hour of downtime costs, how many people use a
screen, or what deadline the system must meet. Those are facts only the owner
holds. The report asks for each one by name and leaves the value empty, so a
reader never mistakes an estimate for a measurement.

## Where it appears

- `report.json`: `risks[].business_impact.proven`, `.inferred_from`, `.owner`,
  `.level_class`, `.level_basis`, plus `.cost` and `.time`, which state that the
  figure is not derivable and needs the owner's answer.
- `report.html`: the risk table's "Business impact" column, one line per class,
  and the "Business impact, in three classes" block inside each risk.
- `owner_facts_needed`: the deduplicated list of owner questions across all
  risks.
