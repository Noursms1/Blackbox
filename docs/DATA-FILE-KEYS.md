# Data files and the keys the code reads from them

A declaration file is a data file: a JSON, YAML or TOML document whose keys the
code reads by name. Nothing in a tree states which code reads which key, so a
declaration that nothing reads looks exactly like one that decides a run, and a
key that was renamed looks exactly like a key nothing needed. `blackbox keys`
and the report's `data_file_keys` section answer that from the tree itself.

## What it answers

1. **Which data files the tree holds, and what keys each defines.** JSON is
   parsed. YAML and TOML are read by an indentation and a section scan that reads
   key names and not values; each file says which of the two read it, so a key
   the scan misses is a gap in the scan and not a claim about the document. A
   file with more than 400 keys lists the first 400 and states the count.
2. **What reads a given file.** A read site is a file read whose target is a path
   expression built from string constants, including a module-level constant
   (`os.path.join(BASE_DIR, "config", "x.json")`) and a local one
   (`target = path or DECLARATIONS_PATH`). The expression's components are
   matched against the data file's own path; a suffix match on the whole
   component list is the strong one, a basename-only match is reported as weaker.
3. **Which keys are read, in which function, at which line.** The document a read
   produces is followed through return values, parameters passed at call sites in
   this tree, `or` defaults and `.get`/`[]`/`setdefault` derivations. Each key
   read is recorded with the function, the line and the name it was read from.
4. **Which entry point reaches that code.** Callers come from the call layer, plus
   one link the call layer refuses: `from engine import class_filter` followed by
   `class_filter.decide(...)` is an `attribute_call` to the call layer and is
   resolved here through the module name, and the row says so.

## What it does not answer

- A path built at run time from a variable, an argument or the environment is not
  matched, and its read site is not reported at all rather than guessed.
- YAML anchors, merge keys and multi-document streams are not resolved.
- The document is not followed through a container, a class attribute or a global
  that is reassigned at run time. Those key reads are counted per module in
  `unattached_key_reads`, so the gap has a number.
- A key under a key the code reads and selects at run time (a tool id, a program
  name) is counted as `keys_read_through_a_parent`. That is not evidence the row
  is used and not evidence it is dead; the report says both.
- Question 3 of the declaration family, what a run does when a key is missing or
  wrong, is **not** answered here. The section names the branches that read a
  value; it does not model what the value does to them.

## The measured case

On `Noursms1/curated-arsenal` at `9e833da`, `config/tool_output_classes.json`
holds 56 keys. The readers are `engine/class_filter.py:load_declarations` (opens
it at line 78, `json.load` at 79, `setdefault` on `tools` at 84 and
`prohibited_actions` at 85) and `engine/class_filter.py:_decide` (keys `tools` at
168, `prohibited_actions` at 170, then the row keys `action` 186,
`output_classes` 193 and 199, `emits_no_findings` 200 through
`declared.get(tool_id)`). Both are reached from `app.py:api_run_tool`
(`_class_filter_or_deny` -> `_class_filter_for` -> `decide` -> `_decide`) and
`app.py:api_tool_suggestions` (`_suggestion_verdict` -> `_class_filter_for` ->
`decide` -> `_decide`).

`decide`, `_row_class`, `declared_classes` and `check_override` sit in the same
file and are **not** readers of it: `decide` reads the decision dict `_decide`
returns, `_row_class` reads a row of the program's ineligible list,
`declared_classes` reads `class_library.CLASSES`, and `check_override` reads the
override dict. The section reports them under `not_readers` with the object each
one actually reads, because a function beside the code that reads a file is not
a reader of it.

## Why the module took three fixes

All three defects were the same class: the tool reported a fact it had not
established. A key under a read key was reported dead (54 of 56 keys). A key read
inside a nested definition was attributed to the function around it. And a
document-returning function was noted only after the round's change check, so a
`.get`-derived binding was followed only when the seed had already bound the
document. Each is now held by a test in `tests/test_v143_data_file_keys.py`.

## What a missing or wrong value does

Every key read carries a `dependence` row, and `blackbox keys` prints it under
the key:

```
      missing or wrong: absent gives None (get with no default);
      default at line 186, then passed to a call;
      the default after `or` is used, and the default is then passed to a call
```

Four fields, in the order they answer the question:

- `absent_value`: what the read produces when the key is not there. `None (get
  with no default)`, `the default passed to get()`, `KeyError` for `[k]`, and
  for `setdefault` the default plus the fact that the key is created with it.
- `consumer`: the statement the value decides - `default` after `or`,
  `compared`, a branch test, `returned`, `passed to a call`, `bound to a name`,
  or its own statement.
- `line`: where that consumer is.
- `then` and `then_line`: when the consumer is a default, what the default is
  then used for, one step out.
- `on_absent`: what the program does with the absent value, in words.

Three counters state how much of this was established. `dependence_rows` is
every attached key read, `dependence_known` those with a stated consequence, and
`dependence_unknown` those whose value leaves the statement for a call this
layer cannot follow - a function argument, a method on another object, a
returned value consumed elsewhere. Unknown is printed, not omitted: a report
that said nothing about 32 of 158 reads would read as if it had answered for all
158.

On `curated-arsenal` at `9e833da`, `config/tool_output_classes.json`:

| reader | key | absent gives | decides |
| --- | --- | --- | --- |
| `_decide` | `tools` 168 | `None` | `or {}` default, bound to a name |
| `_decide` | `prohibited_actions` 170 | `None` | `or []` default, bound to a name |
| `_decide` | `action` 186 | `None` | `or ""` default, then passed to `str()` |
| `_decide` | `output_classes` 193 | `None` | `or []` default, then passed to `sorted()` |
| `_decide` | `output_classes` 199 | `None` | `or []` default, bound to a name |
| `_decide` | `emits_no_findings` 200 | `None` | compared `is True`, so the branch is not taken |
| `load_declarations` | `tools` 84 | `{}` | `setdefault`, key created, call value dropped |
| `load_declarations` | `prohibited_actions` 85 | `[]` | `setdefault`, key created, call value dropped |

### What this does not do

The row is a reading of the statement the read sits in, not a data-flow proof.
It does not follow the value across a call boundary, so a key passed into a
function is `unknown` with that reason and counted. It does not model what a
wrong value does when the type is wrong but the key is present: `output_classes`
holding a string instead of a list is `sorted("abc")`, which this layer reports
as "the default is not used" and nothing more. And it says what the program does,
not whether that behaviour is correct.

## The reads that cannot be traced, by cause

`key_reads_unattached` counts every key read whose document the layer could not
follow to a data file in the tree. On `curated-arsenal` at `9e833da` that is
25,729 reads over 565 modules - not one hotspot, so the number is not a missing
link in one file. `key_reads_unattached_by_cause` splits it:

| Cause | Reads |
| --- | --- |
| an attribute or expression, not a name | 497 |
| a parameter no caller in the tree hands a traced document | 2,989 |
| a name bound from a call | 7,944 |
| a name bound from a subscript | 1,550 |
| a name bound to none of those | 12,749 |

The last row is the honest one: the layer could not establish what the name is
bound to, and says so rather than filing it under a cause it did not check. What
the table settles is that the gap is mostly dictionaries that never came from a
file in this tree - request payloads, rows returned from a call, one entry of a
larger structure - so closing it would take a data-flow layer this tool does not
have, not a fix in this one. The counts are printed by `blackbox keys` and in the
page, and a test holds that the causes add up to the total.

## YAML and TOML are parsed, not scanned

The first version read YAML by indentation and TOML by section header, which
meant a key the pattern did not match was reported as absent. Both are parsed
now, and each file's record says which parser produced its keys:

- YAML: `yaml.compose_all`, so an anchor, a merge key (`<<: *defaults`) and a
  second document all resolve, and each key carries the line from the parser's
  own node marks. A mapping's merged keys are added under the mapping that
  merges them, which is where the format says they are.
- TOML: `tomllib`, so a dotted key, an inline table and an array of tables
  resolve. A parser keeps no line numbers, so each key's line comes from a name
  scan beside it and is reported as the line where that name is written; a key
  the scan cannot place carries line 0 rather than a guessed line.

`pyyaml>=6.0` is a dependency, not an optional extra: a parser CI does not
install would mean CI reads YAML one way and a developer's machine another. When
no parser can be imported at all, the record says `yaml-key-scan (no YAML parser
installed)` or `toml-key-scan (no TOML parser installed)` instead of passing the
scan off as a parse. A document the parser rejects is reported with the parser's
error and no keys, rather than as a file with no keys.
