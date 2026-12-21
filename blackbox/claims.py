"""The claim vocabulary, in one place, so it cannot drift between artefacts.

A claim is what a probability number is a probability of. The model keeps four
classes apart - structure, reachability, execution and occurrence - and the
`claim` field on a finding is one of three of them, because reachability is
reported beside the claim as its own fact rather than as a value of it. That
distinction is easy to lose: the export's vocabulary map has carried four words
while the field has carried three, and a reader comparing them cannot tell which
one a number is.

Every producer imports from here. `tests/test_v124_invariants.py` fails if a
report emits a claim outside the set, if the export's vocabulary stops matching
this module, or if the model document names a class this module does not.
"""

from __future__ import annotations

EXECUTION = "execution"
STRUCTURE = "structure"
NONE = "none"

# What the `claim` field may be. Order is deliberate: strongest first.
CLAIMS: tuple[str, ...] = (EXECUTION, STRUCTURE, NONE)

# The four classes the model separates. `claim` uses three of them; reachability
# is its own fact on the row (`reachability`, `reachability_established`) and is
# never written into `claim`.
REACHABILITY = "reachability"
CLASSES: tuple[str, ...] = (EXECUTION, REACHABILITY, STRUCTURE, NONE)

MEANINGS: dict[str, str] = {
    # The export used to say "observed to execute, in a trace supplied with the
    # run", which is narrower than the engine: a path from the startup screen is
    # an execution claim too, and no trace is needed for it. One sentence now
    # covers what the engine actually emits.
    EXECUTION: "the code runs: observed in a trace, or reached from the startup "
    "screen, which runs on every launch",
    REACHABILITY: "a path from an entry point reaches the code; nothing shows the "
    "path is taken",
    STRUCTURE: "the code exists and the graph links it, but no path from an entry "
    "point reaches it",
    NONE: "no path was found; unproven, not disproved",
}

# The export restates the vocabulary it ships, so the document and the engine
# cannot disagree about what a word means.
VOCABULARY: dict[str, str] = dict(MEANINGS)


def is_claim(value: object) -> bool:
    """Whether a value is a claim the engine is allowed to emit."""

    return str(value) in CLAIMS
