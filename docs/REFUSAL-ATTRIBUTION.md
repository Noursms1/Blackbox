# Which refusals name the party that refused

A run records refusals. A reader of that record needs to know which party
refused: the program's own policy, or this application's guard. The two are
different facts, and a sentence that names neither leaves the reader guessing.

`blackbox refusals <path> --guard-module <m> --scope-module <m>` reads every
refusal sentence in the tree and reports, per sentence, the module and function
that emits it, whether the sentence's own words name a party, and whether the
same sentence is emitted from more than one module.

On `curated-arsenal` at `9e833da`, with `engine.net_guard` as the guard and
`engine.scope` and `engine.policy_out_of_scope` as the scope modules:

```
Refusal sentences: 1289 (1130 distinct)
Name a party: 144
Name no party: 1145
Attributed by their module: 22
Emitted by more than one module: 61
```

- The guard's 8 sentences all name a party, and name it in the words: "%r is
  not in this run scope, so the request was not sent".
- The scope modules' 14 sentences name none: they are argument validations
  ("empty target", "target must be a string"), which refuse a malformed target
  rather than an out-of-scope one.
- 61 sentences appear in more than one module, so the same sentence covers more
  than one emitter - the shape the question asks about, found by text rather
  than by reading each one.
- 1,267 sentences are emitted from modules the caller did not name, so their
  party is "not stated by the module" rather than guessed.

## What it does not establish

- The layer reads the tree, not a run. It cannot say which of these sentences a
  particular run recorded; it says which sentences exist, who emits each, and
  whether the words name a party.
- A sentence assembled at run time from pieces is not one literal and is not
  listed.
- Whether a sentence names a party is read from its words. The words are listed
  beside the verdict so a wrong match is visible rather than hidden.
