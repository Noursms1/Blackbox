# What a remediation may write

The replacement a remediation puts in place is a **kind** from a closed enum, rendered per
(language, context) only where a fixture has shown the edited file still parses. This page
records why, what is proved today, and what is refused.

## The finding this exists for

The sanitizer wrote one bare token, `<REDACTED_SECRET>`, into every language it touched.
In a configuration line that is a value. In Python, JSON and JavaScript a bare token where a
value belongs is a **syntax error**, so the repair produced a file that no longer parses.

Measured here, with the previous sanitizer's own output:

- Python - `password =<REDACTED_SECRET>` fails `ast.parse`.
- JSON - `{"password": <REDACTED_SECRET>}` fails `json.loads`.
- JavaScript, Java, Go, PHP - the same bare token in a value position is a syntax error in
  each, and none of them is measured here because no parser for them is installed in this
  environment. Their cells are refused rather than claimed.

The owner's record of the incident is **three of five languages had the repair breaking the
file**; two of those three are measured above and the third shares the mechanism. The figure
stays in this document after the fix, because the reason the freeze exists is the damage, not
the repair.

A repair that breaks the file is a second kind of damage, not a repair. So there are two
report states and no third: **neutralised, with a parse check**, or **refused as not
expressible**. "Fixed" is never reported for a file that no longer parses.

## The enum

`remove_value`, `redact_placeholder`, `env_reference`, `config_reference`.

There is no field anywhere in a stored document for replacement text, and a document that
carries one is refused when it is read rather than ignored. The prohibition is on a
replacement *string supplied by a proposal*, because that string could be a new credential;
the sanitizer's own fixed output is not that.

`remove_value` and `redact_placeholder` neutralise: they kill the secret and usually break
the function, and a proposal says so in its own text. `env_reference` and `config_reference`
are the reconnection path, and each is a separate proposal with its own approval. Neither of
those two renderings exists in this build yet, so asking for one is a refusal, not an
invented syntax.

Quoting a bare value to make it parse is a **type change**: the value was not a string and
the edit would make it one. That is refused, not done.

## The matrix, with its denominator

Nine languages crossed with two contexts is eighteen cells. The languages are the five with a
`SECRET` rule (`Python`, `Java`, `JavaScript`, `Go`, `PHP`) and the four configuration formats
the generic text scanner reaches (`INI Configuration`, `Environment File`, `JSON`, `YAML`).
The contexts are a quoted value and a bare value.

| cell | state | why |
| --- | --- | --- |
| Python / quoted | expressible | `"REDACTED_SECRET"` keeps the value a string; `ast.parse` accepts the edit |
| JSON / quoted | expressible | `"REDACTED_SECRET"`; `json.loads` accepts the edit |
| INI Configuration / bare | expressible | `REDACTED_SECRET`; `configparser` accepts the edit |
| Environment File / bare | expressible | `REDACTED_SECRET`; the key=value lines still parse |
| Python / bare | refused | a bare token is a syntax error where a value belongs, and quoting would change the type |
| JSON / bare | refused | a bare token is not a JSON value |
| INI Configuration / quoted | refused | an INI value is a string already; quotes would land in the value |
| Environment File / quoted | refused | an environment value is a string already; quotes would land in the value |
| Java, JavaScript, Go, PHP / bare | refused | the value is not a bare token in these languages: a bare identifier where a string value belongs is a different type, and in each of them it does not compile. A parser would not change this |
| Java / quoted | expressible | `"REDACTED_SECRET"`; the tree-sitter Java grammar at the pinned version accepts the edit and the value is still a `string_literal` |
| JavaScript / quoted | expressible | `"REDACTED_SECRET"`; the pinned JavaScript grammar accepts it and the value is still a `string` |
| Go / quoted | expressible | `"REDACTED_SECRET"`; the pinned Go grammar accepts it and the value is still an `interpreted_string_literal` |
| PHP / quoted | expressible | `"REDACTED_SECRET"`; the pinned PHP grammar accepts it and the value is still a `string` |
| YAML / quoted and bare | refused | held back by the ruling for its own reason - a YAML parser carries anchors, aliases, tags and duplicate keys, so a parse is not proof that the structure survived. No tag-executing parser is used here |

The first distribution this table carried was **wrong and was corrected**, and it is recorded
here rather than replaced silently, because the reason for a refusal is part of the evidence: it
listed ten cells as `no_parser`. Four of those - Java, JavaScript, Go and PHP with a **bare**
value - are type changes, and a parser would not open them. The corrected distribution over the
same eighteen cells is: **4 proved, 6 waiting on a parser, 6 bare-value type changes, 2
quoting-inside-a-value cells** (the INI and environment quoted cells, where the value is a
string already and quotes would land in it).

**Correction, 26 December 2026 (second): the four quoted cells in Java, JavaScript, Go and PHP
are proved, and the distribution moved again.** The four grammars entered the environment at the
versions `pyproject.toml` pins, and each cell was proved **against `render()`'s own output** placed
in a real statement in that language - no error node, the value still a string literal, every byte
outside the replaced span identical, and the secret absent - in
`tests/test_v181_the_four_quoted_cells_are_proved_against_the_renderer.py`, one cell per commit.
The distribution is now: **8 proved, 2 waiting on a parser, 6 bare-value type changes, 2
quoting-inside-a-value cells** over the same eighteen. The `no_parser` reason is down by exactly
the four that moved, and the only cells left carrying it are the two YAML cells, which are held
back by the ruling's own condition rather than by a missing install. The earlier figures are kept
above rather than replaced, because a count that quietly changes is not evidence.

**Eight expressible, ten refused, eighteen cells** - and of the ten, six are refused because no
rendering keeps the value's type and four because the YAML cells are held back. `render.matrix()` computes the counts
from the table rather than stating them, `render.prove()` runs the parser for every
expressible cell, and `tests/test_v173_the_replacement_is_a_closed_enum.py` holds that every
cell is in exactly one of the two sets and that each expressible one parses.

There is no fallback from one kind to another: a cell that cannot be rendered raises
`replacement_not_expressible` with the reason, and nothing quietly substitutes `remove_value`.

## Proposals and verifications written before the freeze

A rendering is part of a proposal's identity, so a proposal written by a renderer this build
does not trust is **not applicable** - not silently, and not "it is fine now that the fix is
in". `proposals.renderer_version` (migration 11) records which renderer wrote the replacement;
the column's empty default is how a row written before the version existed is recognised. An
apply of a `SEC-SECRET` proposal whose version is empty or not this build's refuses with:

```
proposal_predates_the_renderer: proposal N was written by renderer unrecorded and this
build writes 1. A secret proposal from an older renderer may carry a replacement that
breaks the file, so it is not applicable: propose it again
```

What a reader sees is that sentence, naming the row's renderer and this build's. The fix is to
propose the item again, which produces a proposal whose replacement is a proved cell or a
refusal at proposal time.
