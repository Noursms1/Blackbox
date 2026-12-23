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
