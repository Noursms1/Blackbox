# The C# call contract: what a call site is, what resolution means, and what is refused by name

This is a design, and it is written before the layer it judges is changed. It
answers four questions in C#'s own terms: what counts as a call site, what an
edge claims, the order the resolver follows, and the name of every reason it
will not answer a call. The fixture beside it,
`tests/test_v189_csharp_call_contract.py`, is the document turned into a corpus
and a table, and it is red on the tree it lands on.

**The layer already exists and this document does not describe a new one.** At
`7467718`, `blackbox/callgraph_csharp.py` is 553 lines, C# is in
`callgraph.LANGUAGES`, decision 34 records it as accepted on 25 December 2026,
and `docs/EXIT-PROOF-CSHARP.md` publishes two measurements: 12,959 of 47,904
call sites on JamesNK/Newtonsoft.Json at `52fa3ae` (27.05%) and 4,750 of 34,562
on App-vNext/Polly at `2f2627d` (13.74%). Those numbers measure the layer as it
is. They are not evidence that it meets this contract, and the corpus below
shows it does not: on six files and 17 call sites, the layer records 16 call
sites, resolves 8, and one of the 8 is an edge to a declaration the source does
not name.

## 1. What a call site is

A call site is one syntactic place where the source asks for a member or a
constructor to run. In the population:

- an invocation, `M()`, `x.M()`, `T.M()`, `this.M()`, `base.M()`, `new T().M()`,
  and a call written across lines (recorded where the callee's name is);
- an object creation, `new T(...)` and the target-typed `new(...)`;
- a constructor initializer, `: base(...)` and `: this(...)`, which run a
  constructor as surely as `new` does.

Not in the population, and stated rather than counted: `nameof`, `typeof`,
`sizeof`, `default`, `checked` and `unchecked`, which are operators with a
call's syntax; an operator applied as `a + b`, which names no member; an
attribute application; an indexer use `x[i]`; and a method group converted to a
delegate, `Action a = M`, which is not an invocation. Today `nameof` is recorded
as a call site and refused as `builtin`, and `typeof` is not recorded at all, so
two operators of the same kind are treated two different ways and the denominator
counts one of them. That is a decision below, not a bug to fix quietly.

A file that does not parse contributes no call sites and is counted as a file
that did not parse. Its calls are not in the denominator and its file is in the
file rate, and the two are published separately.

## 2. What resolution means

An edge runs from the call site to exactly one definition in the same tree, and
it claims one thing: **the source at this site, read by C#'s lookup rules as far
as a parse tree carries them, names this declaration and no other.**

- The source of an edge is the member declaration the call sits in: a method, an
  instance constructor, a static constructor, a property accessor, a field
  initializer, or a local function. A type is never the source of an edge. A call
  inside a property accessor is not a call by the class; a call inside a local
  function is not a call by the method around it.
- The target of an edge is a declaration: a method, a constructor, or a local
  function. An edge to a type, to a namespace, or to a member the tree does not
  declare is not an edge.
- An edge does not claim the call runs, that a virtual call lands on that body,
  that a delegate points there, or that the file compiles. It claims the name
  resolves to that declaration in the source as written.

Node identity today is one node per declared name: `Type#M` names every `M` the
type declares, and the overloads that collapse are counted in
`definitions_redefined`. Whether identity should carry the parameter count is
decision D2 below.

## 3. The resolution order

First match wins. A step that cannot answer refuses; it never falls through to a
guess, and no step is decided by the capitalisation of a name.

1. **The callee is an expression** (a lambda, a conditional, a cast, a
   conditional-access chain): `dynamic_callee`.
2. **`base.M()`**: the base type from the declaration's base list, when that
   type is in this tree; otherwise `base_not_followed`.
3. **A simple name `M()` or `this.M()`**: the caller's own body first, so a local
   function in the caller resolves; then a local, a parameter or a delegate held
   in either (`local_binding`); then the members of the enclosing type and of its
   base types in this tree; then a member reached through `using static`
   (`using_static`); otherwise `unknown_name`.
4. **`T.M()`**: `T` is resolved as a name, not as a shape. If its head is a
   local, parameter, field or property of the caller **or of a base type in this
   tree**, the call is on a value and not on a type: `attribute_call` while the
   resolver does not carry the receiver's declared type, and decision D1 when it
   does. Otherwise `T` is looked up in the enclosing namespace, then in the
   `using` namespaces, then in the `using` aliases; a type this tree declares is
   searched together with its base types; anything else is `unknown_class`.
5. **`new T(...)`**: `T` resolved as in 4; the constructor whose parameter count
   matches, or the implicit parameterless constructor when the type declares
   none and no argument is written; otherwise `constructor_unknown` or
   `overload_ambiguous`.
6. **`new T().M()`**: as 5, then the member on `T`.
7. **A constructor initializer**: `: base(...)` resolves on the base type,
   `: this(...)` on the declaring type, by the same parameter-count rule.
8. **A receiver whose declared type is an interface**, or a virtual or abstract
   member with implementations in this tree, is not resolved to an
   implementation: `interface_dispatch` or `virtual_dispatch`. The source does
   not choose the body, and an edge to the interface's own declaration would be a
   different claim than the one in section 2.

## 4. Refusals, by name

Each reason names the construct that triggers it and what would answer it.

| Reason | The construct that triggers it | What would answer it |
| --- | --- | --- |
| `attribute_call` | a receiver that is a local, parameter, field or property, whose declared type the resolver does not carry | decision D1 |
| `interface_dispatch` | the receiver's declared type is an interface | decision D3 |
| `virtual_dispatch` | the member is virtual or abstract and this tree declares implementations | decision D3 |
| `unknown_class` | `T.M()` where `T` is not a type in this tree, including the BCL | the other assembly's source, or a reference list this layer does not read |
| `unknown_name` | a name that neither the caller, its types, nor its namespaces declare | nothing: the tree does not contain the callee |
| `base_not_followed` | `base.M()` where the base type is not in this tree | the base type's source |
| `constructor_unknown` | `new T(...)` where `T` is in the tree and no constructor matches | decision D2 |
| `overload_ambiguous` | several declarations match and parameter count does not choose | decision D2 |
| `generic_call` | `M<T>()` or `T.M<T>()`: type arguments are not matched to type parameters | matching type arguments by name and count |
| `local_binding` | the callee is a delegate held in a local or a parameter | data flow this layer does not do |
| `using_static` | a member reached through `using static` | resolution through the imported type |
| `dynamic_callee` | the callee is itself an expression | data flow |
| `unparsed` | the file did not parse | a grammar that parses it |

`base_call` is retired: it said "the base class is not in this tree" and was
returned whether or not that was true. On the corpus it is returned for
`inherit.cs:16`, where `Legacy.Inherit.Base` is in the tree three lines above the
call.

## 5. What the corpus shows today

Six files, 17 call sites, hand-counted, with the graph written out by hand. At
`7467718` the layer records 16 sites, resolves 8 and refuses 8:

| Site | The construct | Today | Under this design |
| --- | --- | --- | --- |
| `shadow.cs:32` | `Repo.Open()`, where `Repo` is an inherited field of type `Store` and also the name of a type | edge to `Legacy.Shadow.Repo#Open` | never that edge; `attribute_call` today, `Store#Open` under D1 |
| `shadow.cs:33` | `store.Close()`, `store` an `IStore` parameter | `attribute_call` | `interface_dispatch` |
| `shadow.cs:34` | `Console.WriteLine` | `unknown_class` | `unknown_class` |
| `inherit.cs:14`, `:15` | `this.Step()`, `Step()`, declared on a base type in the tree | `unknown_name` | edge to `Base#Step` |
| `inherit.cs:16` | `base.Step()` | `base_call` | edge to `Base#Step` |
| `ctor.cs:12` | `: base(1)` | not recorded | edge to `Base#<init>` |
| `ctor.cs:19` | `Init()` in the static constructor | edge sourced at `Boot#<init>`, the instance constructor's node | edge sourced at the static constructor |
| `ctor.cs:24` | `Init()` in the instance constructor | edge sourced at `Boot#<init>` | unchanged |
| `accessors.cs:7`, `:11`, `:12`, `:15` | calls in a field initializer and in three accessors | four edges whose caller is the type `Holder` | four edges, four callers, none of them the type |
| `local.cs:9` | `Helper(y)`, inside the local function `Twice` | edge sourced at `Outer#Run` | edge sourced at `Twice` |
| `local.cs:10` | `Twice(1)` | `local_function` | edge to the local function's definition |
| `local.cs:11` | `Make<int>()` | `generic_call` | `generic_call` |
| `creation.cs:11` | `new Plain()`, a class that declares no constructor | `constructor_unknown` | edge to the implicit constructor |

Two more facts at the report level, both measured on the corpus. `adapter_limits`
files C# as "read with regular expressions" with no `parser` field, and no C#
rule pack exists in `blackbox/rules/`; the call layer parses C# with
`tree-sitter-c-sharp`. And `nameof` reaches the denominator as a call site,
refused `builtin`, while `typeof` does not reach it at all: a number about the
tool's syntax, not about calls.

## 6. What is cheap, and what is a decision about what the product claims

**Cheap** - mechanical, decidable from the parse tree, no new claim:

- a member table per type: names and declared types of fields and properties, the
  parameter and local declarations, and the base list, followed through base
  types that are in the tree (fixes the wrong edge, `unknown_name` on inherited
  members, and `interface_dispatch` classification);
- a definition and a caller for every member body: accessors, field initializers,
  static constructors and local functions (fixes the type-as-caller edges and the
  collapsed constructors);
- constructor initializers as call sites, resolved by parameter count;
- the implicit parameterless constructor as a definition;
- the reason vocabulary above, including the retirement of `base_call`;
- the report naming `tree-sitter-c-sharp` for C# instead of "regular
  expressions";
- taking `nameof`/`typeof` out of the population.

**A decision about what the product claims** - each changes a published number or
a sentence a customer can read:

- **D1. Receiver typing.** Does a call on a field, parameter or local whose
  declared type is in the tree resolve to that type's member? On Newtonsoft.Json
  this is 12,571 `attribute_call` refusals and 17,285 `unknown_class`, so the
  share moves more from this one decision than from every cheap item above. It
  turns the resolver from "what the source names" into "what the compiler would
  bind", which is a stronger claim and a larger surface to be wrong on.
- **D2. Overload identity.** One node per name (today) or one per name and
  parameter count? Without it a call graph cannot answer "who calls this
  overload", and with it every published node id and `definitions_redefined`
  change meaning.
- **D3. Dispatch.** Is a call through an interface or a virtual member an edge to
  the declaration the source names, or a refusal by name? The fixture refuses it;
  that is this design's reading, and it is his to reverse.
- **D4. The population.** Are `nameof` and `typeof` call sites? Keeping them
  keeps the denominator larger and the share smaller, and neither number then
  describes calls.
- **D5. The published number.** May `docs/CAPABILITY-BASELINE.md` keep a C# share
  while this fixture is red? His rule is that nothing is claimed analysed because
  a label exists, and the layer's own exit proof currently carries the share
  without this contract behind it.

## 7. The denominator the feature would publish

On the corpus: **17 call sites, 14 resolved, 3 refused** - one `interface_dispatch`,
one `unknown_class`, one `generic_call` - over 6 files, 6 of 6 parsed.

On a real tree the published pair is the same shape and is never a bare
percentage: resolved edges and the call sites they are out of, the refusal count
by reason, and the file rate, each naming the tree and the commit it was read
at. The two figures this layer publishes today (47,904 and 34,562 call sites)
become the *before* of the same pair, not a comparable share.

## 8. The change list

Ordered, each item with the file it touches and the test that flips.

1. `blackbox/callgraph_csharp.py`: a member table (fields, properties,
   parameters, locals, base lists) and name resolution through it, replacing the
   capitalisation test. Flips `shadow.cs:32` (no wrong edge), `inherit.cs:14-16`,
   `shadow.cs:33`.
2. `blackbox/callgraph_csharp.py` and `blackbox/callgraph.py`: definition nodes
   and callers for accessors, field initializers, static constructors and local
   functions. Flips `accessors.cs:7,11,12,15`, `ctor.cs:19`, `local.cs:9,10` and
   the "no type is a caller" test.
3. `blackbox/callgraph_csharp.py`: `constructor_initializer` recorded as a call
   site and resolved by parameter count. Flips `ctor.cs:12` and the population
   test.
4. `blackbox/callgraph_csharp.py`: the implicit parameterless constructor as a
   definition. Flips `creation.cs:11`.
5. `blackbox/callgraph.py`: `REASON_BASE_NOT_FOLLOWED` in place of
   `REASON_BASE`, `interface_dispatch`, `virtual_dispatch`,
   `overload_ambiguous`; `builtin` leaves the C# path with `nameof`/`typeof` out
   of the population. Flips `shadow.cs:33`, `shadow.cs:34` stays, and the
   vocabulary test.
6. `blackbox/gaps.py`: `adapter_limits` names `tree-sitter-c-sharp` for C# by
   reading the call layer's `LANGUAGES` when no adapter declares a parser. Flips
   the report test.
7. Tests and documents that encode the old rules move in the same commit as the
   rule: `tests/test_v157_csharp_call_graph.py` (its `base_call`,
   `local_function`, `constructor_unknown` and `builtin` assertions),
   `docs/EXIT-PROOF-CSHARP.md`, `docs/LANGUAGE_COVERAGE.md`,
   `docs/CAPABILITY-BASELINE.md` Ownership row, `docs/DECISIONS.md` 34.
8. Re-measure on JamesNK/Newtonsoft.Json at `52fa3ae` and App-vNext/Polly at
   `2f2627d`, and publish the new pair with both commits, so the movement from
   27.05% and 13.74% is a measurement rather than a claim.
9. The baseline row keeps no C# share until 1-8 land and this fixture is green
   (D5).

## What this does not do

It does not implement any of the above. It does not merge. It does not change
`master`. It does not decide D1 to D5. And it does not claim that a C# call graph
is a capability: a layer that resolves 27% of the call sites it records, one of
which points at the wrong declaration on a six-file corpus, is a classification
of names, and the point of this fixture is that the difference is measurable.
