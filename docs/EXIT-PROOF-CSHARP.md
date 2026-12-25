# Exit proof: the C# call layer

This is the written exit proof for one slice of gate 4, the C# call graph. It
states what was claimed, what proves it, what the layer refuses by name, and
what the slice does not prove. A slice ends with this document, not with the
impression that it worked.

## The claim, and the row that carries it

C# is read by the call layer from a parse tree, and the layer answers five call
shapes while counting every other call by the reason it could not answer it.

One row supports that sentence: `docs/CAPABILITY-BASELINE.md`, **Ownership /
Call Graph**. No other sentence in the product may state the C# coverage more
widely than that row does.

## What was built

| File | What it does |
| --- | --- |
| `blackbox/callgraph_csharp.py` | Definitions and call sites from the `tree-sitter-c-sharp` parse tree, and the resolver with its own refusal reasons |
| `blackbox/callgraph.py` | C# in `LANGUAGES` with its parser, `csharp_texts` through `build_call_graph`, the resolver dispatch, and the per-language counts |
| `blackbox/scanner.py` | The `.cs` text the scanner already redacts now reaches the call layer |
| `pyproject.toml` | `tree-sitter-c-sharp==0.25.1`, declared beside the module that imports it |
| `scripts/measure_call_graph.py` | `--lang csharp`, so the figures below are reproducible from the tree |
| `tests/test_v157_csharp_call_graph.py` | Six tests: the shapes, every refusal, no cross-type bare-name resolution, an unparsed file, the declared grammar, and the scanner path |

## Red first, then green

The fixture was written before the layer existed and run against the base
commit `9f17b3b`. All six tests failed, for the reasons the change removes:

```
FAILED tests/test_v157_csharp_call_graph.py::test_the_shapes_csharp_lets_this_layer_answer_resolve
FAILED tests/test_v157_csharp_call_graph.py::test_every_call_it_cannot_answer_is_counted_with_its_reason
FAILED tests/test_v157_csharp_call_graph.py::test_a_bare_name_is_not_resolved_into_another_type
FAILED tests/test_v157_csharp_call_graph.py::test_a_file_that_does_not_parse_is_counted_and_not_analysed
FAILED tests/test_v157_csharp_call_graph.py::test_the_grammar_is_declared_and_imported_by_the_module_that_uses_it
FAILED tests/test_v157_csharp_call_graph.py::test_a_csharp_project_reaches_the_call_layer_through_the_scanner
6 failed
```

`build_call_graph()` took no `csharp_texts` argument, `pyproject.toml` declared
no C# grammar, and the scanner's `files_by_language` had no `C#` key. With the
layer in place the same file passes: `6 passed`.

## The measurement

Two real trees, each named with the commit it was read at. The denominator is
the call sites this layer records, not the files.

| Tree | Commit | Files | Unparsed | Definitions | Call sites | Resolved | Share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| JamesNK/Newtonsoft.Json | `52fa3aef1f2cadcd3a3f874251eddc98d3efbbaa` | 951 | 0 | 8,389 | 47,904 | 12,959 | 27.05% |
| App-vNext/Polly | `2f2627dd1dc7e28d3112aef375ad55f4152c45fb` | 803 | 0 | 4,904 | 34,562 | 4,750 | 13.74% |

Refusals on Newtonsoft.Json, by reason: 17,285 `unknown_class`, 12,571
`attribute_call`, 2,370 `generic_call`, 1,015 `constructor_unknown`, 844
`unknown_name`, 358 `builtin`, 322 `base_call`, 142 `local_binding`, 32
`local_function`, 6 `dynamic_callee`, 34,945 in total.

Refusals on Polly, by reason: 12,012 `attribute_call`, 8,848 `unknown_class`,
5,530 `generic_call`, 1,238 `unknown_name`, 628 `builtin`, 532 `local_binding`,
492 `constructor_unknown`, 416 `dynamic_callee`, 100 `local_function`, 16
`base_call`, 29,812 in total.

The two shares are not one figure and are not averaged: a share depends on the
tree, and the trees differ in how much of their code is fluent chains, BCL
calls and generic methods. Polly's 5,530 `generic_call` refusals and Newtonsoft's
17,285 `unknown_class` refusals are the two shapes that pull the two shares
apart.

Reproduce:

```
git clone https://github.com/JamesNK/Newtonsoft.Json /tmp/newtonsoft
git -C /tmp/newtonsoft checkout 52fa3ae
python scripts/measure_call_graph.py /tmp/newtonsoft --lang csharp --out /tmp/newtonsoft.json

git clone https://github.com/App-vNext/Polly /tmp/polly
git -C /tmp/polly checkout 2f2627d
python scripts/measure_call_graph.py /tmp/polly --lang csharp --out /tmp/polly.json
```

## The audit of the edges

A share says how many calls were answered, not whether the answers are right.
The edges were checked against the source text at the line each one records:

- **The callee's name is on the recorded line.** Newtonsoft.Json: 12,958 of
  12,959. The one exception is a call written across two lines
  (`FuzzRegressionTests.cs:123`), whose name is on the line below the one the
  expression starts on. Polly: 4,750 of 4,750.
- **A cross-type edge names the owning type near the line.** Newtonsoft.Json:
  4,248 of 4,248 cross-type edges have the owning type's simple name on the
  recorded line. Polly: 2,087 cross-type edges, 1,657 with the type's name on
  the recorded line and 430 without; in those 430 the name is within the three
  lines above the call in 430 of 430 cases, because the receiver was
  constructed earlier in the same fluent chain.

No edge in either tree rests on a name that is not in the source near the line
the edge records.

## What the layer refuses, by name

`attribute_call` (the receiver is a variable, a field or a property, and a parse
tree does not carry its type), `unknown_class` (`Type.M()` where `Type` is not a
type in this tree, which includes the whole BCL), `constructor_unknown`
(`new Type()` where the tree declares no constructor), `generic_call`
(`M<T>()` and `Type.M<T>()`: type arguments are not matched by arity),
`base_call` (`base.M()`), `local_binding` (a delegate held in a local or a
parameter), `local_function` (a local function declared in the caller),
`using_static` (a member reached through `using static`), `builtin` (`nameof`
and the keywords beside it), `dynamic_callee` (the callee is itself an
expression), `unknown_name`, and `unparsed`.

One refusal is C#'s own: a PascalCase receiver can be a type or a property, so a
receiver that is a field, a property or a local of the caller is refused rather
than resolved into the type of the same name.

## What this does not prove

- **It is not ownership.** A call edge is a name that resolves to a definition in
  the tree. It says nothing about organisational responsibility.
- **It is not a call graph of the running program.** Interface dispatch,
  delegates, virtual calls and reflection are all outside it, and every one of
  them is counted rather than guessed.
- **It does not resolve through the BCL or through another assembly.** A call on
  a type the tree does not define is refused, which is why `unknown_class` is
  the largest refusal on both trees.
- **An overload set is one node per name.** `Type#M` names every `M` the type
  declares, and `definitions_redefined` counts the overloads that collapsed.
- **A file that parses is not a file that compiles.** There is no semantic
  analysis here, so a call site this layer records is a call site the grammar
  saw, not a call the compiler would accept.
- **The share is a property of the tree.** 27.05% on Newtonsoft.Json and 13.74%
  on Polly are two statements about two trees. Neither predicts a third tree.
- **It says nothing about behaviour.** No code was executed, no equivalence is
  claimed, and a resolved edge is not evidence that the call runs.

## Rollback

One branch on top of `9f17b3b`, and one patch series: the red fixture, the
layer with its row, and a changelog commit that names the layer's commit.
Reverting the series removes C# from `LANGUAGES`, the module, the scanner
wiring, the dependency and the baseline row together, which is the shape the
language plan asks for: each language lands on its own and is reversible on its
own.
