# Language coverage: the plan, and what each phase proves

This document is the plan the language work is measured against. Each phase
names what a language gains, what the report will say about it, what it costs,
and what it deliberately does not do. A phase is done when its test exists and
passes, not when the code compiles.

The rule that binds every phase is the same one the capability baseline states:
a number may not claim more than was looked at. A file that was read and
identified but not analysed is counted and not analysed, and it sits outside the
analysed total. A language whose files are analysed by a regular expression is
named as such, and a language whose files are parsed says which parser read
them.

## Where the languages stand today

- Detection recognises 69 extensions and maps them to 59 labels
  (`blackbox/detector.py`).
- 49 labels are read by the generic adapter's regular expressions: imports and
  symbols where a pattern table exists, nothing where it does not.
- Python, JavaScript, Java, Go and PHP have labelled rule packs
  (`blackbox/rules/`); Python also has the taint analyzer.
- Java has a tree-sitter parser for imports, classes, methods and three
  security findings.
- Python, Ruby, Go, Java, PHP and C# have the call graph, each with its own resolver.
- 16 labels are discovery-only: read, identified, counted, and not analysed.

## Phase one: JavaScript and TypeScript are parsed

**What it delivers.** A tree-sitter adapter for JavaScript, JSX, TypeScript and
TSX that replaces the regular expressions for those four labels. Imports are
read from `import` declarations, `export ... from`, `require()` and dynamic
`import()`, with the line of the statement. Symbols are read from function and
class declarations, class methods, variable declarators bound to functions or
arrows, and, in TypeScript, interfaces, type aliases and enums.

**What it does not deliver.** No call graph, and no cross-file module
resolution: a JavaScript import stays a named edge to an external target, the
same as it does today. The rule packs keep answering the findings question;
this phase does not add findings.

**What the report says.** The adapter names its parser beside the language, the
way Java does, and `adapter_limits` no longer describes JavaScript or TypeScript
as read with regular expressions.

**Cost.** One module, one registry entry, one test file. About a day.

## Phase two: an adapter that runs is an adapter that shows

**What it delivers.** One entry point for findings. `extract_findings` is the
only method an adapter implements, every consumer reads it, and the registry
refuses an adapter that declares a findings method under any other name. The
Java adapter's three security findings move onto that entry point, so they reach
the report's finding list and the ledger through the same call instead of
through a second name that the scanner never looked for.

**What it does not deliver.** No new findings. The Java findings already ran;
this phase makes them visible where they were invisible, and makes the mistake
that hid them impossible to repeat.

**What the report says.** Nothing new in the body: the finding list simply
contains what the adapters found. A test holds the invariant.

**Cost.** One base-class contract, one registry check, one adapter change, two
tests. Half a day.

## Phase three: the discovery-only labels are stated, not implied

**What it delivers.** The report names every label that was counted and not
analysed, with its file count, in the coverage block, and states that those
files sit outside the analysed total. A label that gains an analyser later
leaves that list in the same commit that adds the analyser.

**What it does not deliver.** No analyser is invented for a binary format. A
`.dbf`, a `.jar`, a `.dll` and an Oracle `.fmb` stay discovery-only, because
reading a binary and calling the result an analysis is the failure this phase
exists to prevent.

**What the report says.** "Counted and not analysed: N files in M languages",
with the labels and counts, and the analysed total unchanged by them.

**Cost.** One coverage field, one rendering, one test. Half a day.

## Phase four: the call graph, one language at a time

**Landed: Java.** `blackbox/callgraph_java.py` reads definitions and call sites from the tree-sitter-java parse tree, and `blackbox/callgraph.py` names Java as a language the layer reads. It resolves three shapes and refuses the rest with a named reason: a bare name and `this.m()` inside the class that declares it, a static call on a type the tree defines (same package or named by an import), and `new Type()` when the tree declares a constructor. Refusals: `attribute_call` (the receiver's type is not in the tree), `unknown_class`, `unknown_name`, `super_call`, `constructor_unknown`, `builtin`, `ambiguous_definition`, `unparsed`.

Measured on google/gson at `e44a74a`: 271 files, 5 unparsed, 3,893 definitions, 24,602 call sites, 3,918 resolved edges (15.9%), and 20,684 refusals by reason (13,752 attribute_call, 4,795 unknown_name, 1,333 unknown_class, 782 constructor_unknown, 19 builtin, 3 super_call). Measured on the four Java files in curated-arsenal at `baadd9f`: 418 call sites, 76 resolved (18.2%), 342 refusals. The denominator is the call sites this layer records, and the refusal count is stated beside every percentage for the same reason Ruby's is: a percentage over a denominator that leaves a call style out says more than it knows.


**Landed: PHP.** `blackbox/callgraph_php.py` reads definitions and call sites from the tree-sitter-php parse tree, and `blackbox/callgraph.py` names PHP as a language the layer reads. PHP needed two things Java did not: the grammar was not declared at all, so `tree-sitter-php` is now a declared dependency rather than an unused one, and PHP has no class-file structure to stand in for a namespace, so a name resolves through the file's own `namespace` line and its `use` imports. It resolves four shapes: a function in the caller's own namespace, `$this->m()` and `self::m()` inside the class that declares it, a static call on a type this tree defines, and `new Type()` when the tree declares a constructor. Refusals: `attribute_call` (a receiver whose type is not in the tree, which is most PHP code), `unknown_name`, `unknown_class`, `constructor_unknown`, `parent_call`, `builtin`, `dynamic_callee`, `unparsed`.

Measured on symfony/console at `eb4702f`: 403 files, none unparsed, 3,964 definitions, 24,767 call sites, 5,924 resolved edges (23.9%), and 18,843 refusals by reason (9,196 attribute_call, 5,601 unknown_name, 2,009 builtin, 1,376 constructor_unknown, 331 unknown_class, 282 dynamic_callee, 48 parent_call). The denominator is the call sites this layer records. The larger share than Java is not a better resolver: a PHP function call is written bare far more often than a Java call is, and a bare name in the caller's namespace is the shape this layer answers.

**Landed: C#.** `blackbox/callgraph_csharp.py` reads definitions and call sites
from the `tree-sitter-c-sharp` parse tree, and `blackbox/callgraph.py` names C#
as a language the layer reads. C# needed its grammar declared, the way PHP did,
so `tree-sitter-c-sharp` is a declared dependency rather than an unused one. It
resolves five shapes: a bare `M()` and `this.M()` inside the type that declares
it, `Type.M()` on a type this tree defines (named by the same namespace, a
`using` namespace, or a `using` alias), `new Type()` when the tree declares a
constructor, and `new Type().M()` where the receiver's type is written at the
call site. Refusals: `attribute_call` (a receiver that is a variable, a field or
a property), `unknown_class` (`Type.M()` where the type is not in this tree),
`constructor_unknown`, `generic_call` (type arguments are not matched by arity),
`base_call`, `local_binding` (a delegate held in a local or a parameter),
`local_function`, `using_static`, `builtin` (`nameof` and the keywords beside
it), `dynamic_callee`, `unknown_name`, `unparsed`.

Measured on JamesNK/Newtonsoft.Json at `52fa3ae`: 951 files, none unparsed,
8,389 definitions, 47,904 call sites, 12,959 resolved edges (27.05%), and 34,945
refusals by reason (17,285 unknown_class, 12,571 attribute_call, 2,370
generic_call, 1,015 constructor_unknown, 844 unknown_name, 358 builtin, 322
base_call, 142 local_binding, 32 local_function, 6 dynamic_callee). Measured on
App-vNext/Polly at `2f2627d`: 803 files, none unparsed, 4,904 definitions,
34,562 call sites, 4,750 resolved (13.74%), and 29,812 refusals by reason. The
denominator is the call sites this layer records, and the refusal count is
stated beside every percentage for the same reason it is for the other
languages. Two C# facts a reader should carry: a PascalCase receiver may be a
type or a property, so a receiver that is a field, property or local of the
caller is refused rather than resolved into the type of the same name; and an
overload set is one node per name, which is what `definitions_redefined` counts.

The order is decided and is not a proposal: Java, then PHP, then C#, then
JavaScript and TypeScript, then C and C++. One branch per language, each
landing on its own and each reversible on its own. Java, PHP and C# have
landed.

**What each language delivers.** Definitions and call sites read from a parse
tree, a resolver with its own rules, and its own refusal reasons for every call
it will not turn into an edge. A language enters the call graph only when its
resolver can state what it refuses.

**What each costs.** A resolver is not a grammar binding. The Ruby resolver is
258 lines and the Go resolver 446, and Go needed five refusal reasons and a
`go.mod` reader before a cross-package call could be answered without guessing.
A language is about a week: the parser walker is the cheap half, the resolution
rules and their refusals are the work. The measurement that goes in the baseline
row is the share of call sites the resolver answers on a real tree, with the
refusals counted by reason.

**What the report says.** The call graph names the languages it read and, for
each, the number of call sites it resolved and the reasons it refused the rest.

**What it does not do.** It does not widen the claim in
`docs/CAPABILITY-BASELINE.md` until that row is edited with the new language and
its measurement; the row's own rule is that a capability with no row has no
claim.

## Phase five: a language with no analyser stays discovery-only

This phase is a standing rule rather than a change. A language that has no
analyser is counted and not analysed, it is named in the coverage block, and it
sits outside the analysed total. Nothing is removed from the detector to make
the coverage number look better, and nothing is counted as analysed because a
file was read.

The rule is what keeps the number honest: 49 labels read by regular expression,
three languages with a call graph, one with a taint analyzer, and 16
discovery-only labels are four different statements, and the report must never
collapse them into one.

## Out of scope, deliberately

- A call graph for a language whose call semantics the tree does not carry. The
  Ruby resolver refuses a call with a receiver, including `self`, because Ruby
  decides it at run time. A language that cannot be refused cleanly waits.
- Behavioural equivalence, execution traces for another language, and
  calibration. `docs/CAPABILITY-BASELINE.md` keeps them where it has them.
- Anything that would raise a capability claim without a row in the baseline.
