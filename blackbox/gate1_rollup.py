"""Gate 1 six-state rollup: a projection of the input manifest, nothing stored.

The manifest records what it read: four final states per regular file, each with a
named refusal where it applies. Gate 1's inventory equation has six states, because
it separates kinds of failure the manifest keeps together on purpose. This module is
the mapping between them, and it is a view: it reads the manifest and an optional
analysis run, and it holds no state of its own.

Two rules make it a projection rather than a second source of truth:

* ``Analysed`` is filled only by the analysis run. The manifest never ran a parser,
  so it reports eligibility, and an eligible file waits as ``pending`` until a run
  says it was analysed.
* A manifest state the map does not know raises rather than being dropped. A file
  that was discovered cannot disappear from the inventory because the vocabulary
  grew.

See ``docs/GATE1-ROLLUP.md`` for the map, the invariants and the worked example.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SIX_STATES: tuple[str, ...] = (
    "Analysed",
    "Counted Only",
    "Unsupported",
    "Skipped",
    "Failed",
    "Excluded",
)

# (manifest final state, refusal reason) -> six-state. One source per state; a
# regular file can only land in one place, so exclusivity holds by construction.
MAP: dict[tuple[str, str], str] = {
    ("analysis_ineligible", "binary_not_text"): "Counted Only",
    ("analysis_ineligible", "no_parser"): "Unsupported",
    ("ingestion_refused", "lfs_content_absent"): "Unsupported",
    ("ingestion_refused", "lfs_pointer_malformed"): "Unsupported",
    ("ingestion_refused", "submodule_not_initialised"): "Unsupported",
    ("ingestion_refused", "over_size"): "Skipped",
    ("ingestion_refused", "deleted"): "Skipped",
    ("ingestion_refused", "permission_denied"): "Failed",
    ("ingestion_refused", "unreadable"): "Failed",
    ("ingestion_refused", "conflicted_unresolved"): "Failed",
    ("ingestion_refused", "symlink_target_outside_subject"): "Excluded",
    ("ingestion_refused", "symlink_dangling"): "Excluded",
    ("ingestion_refused", "symlink_target_not_file"): "Excluded",
    ("rule_excluded", "generated"): "Excluded",
    ("rule_excluded", "vendored"): "Excluded",
}


class RollupError(ValueError):
    """A manifest state or reason this view will not guess about."""


@dataclass
class Rollup:
    states: dict[str, int]
    by_path: dict[str, str]
    reasons: dict[str, str]
    pending: bool
    equation_complete: bool
    pending_count: int
    subject_denominator: int
    pending_paths: list[str] = field(default_factory=list)


def rollup(manifest, analysis: dict[str, str] | None = None) -> Rollup:
    """Project a manifest, and optionally an analysis run, onto the six states.

    ``analysis`` maps a path to the outcome the analysis layer produced. Only the
    value ``"analysed"`` fills ``Analysed``; anything else leaves the file pending,
    because this view does not interpret another layer's vocabulary.
    """
    analysis = analysis or {}

    by_path: dict[str, str] = {}
    reasons: dict[str, str] = {}
    pending_paths: list[str] = []

    for path, state in manifest.final_states.items():
        if state == "eligible":
            if analysis.get(path) == "analysed":
                by_path[path] = "Analysed"
            else:
                pending_paths.append(path)
            continue

        reason = manifest.refusal_reasons.get(path)
        key = (state, reason)
        if key not in MAP:
            raise RollupError(
                f"unmapped manifest state for {path}: state {state!r} with reason "
                f"{reason!r} is not in the gate 1 map, and a discovered file cannot "
                f"be dropped from the inventory"
            )
        by_path[path] = MAP[key]
        reasons[path] = reason

    states = {state: 0 for state in SIX_STATES}
    for state in by_path.values():
        states[state] += 1

    subject_denominator = manifest.counts["subject"]["denominator"]
    pending_count = len(pending_paths)

    covered = sum(states.values()) + pending_count
    if covered != subject_denominator:
        raise RollupError(
            f"the inventory does not close: {sum(states.values())} mapped plus "
            f"{pending_count} pending is {covered}, and the subject denominator is "
            f"{subject_denominator}"
        )

    return Rollup(
        states=states,
        by_path=by_path,
        reasons=reasons,
        pending=pending_count > 0,
        equation_complete=pending_count == 0,
        pending_count=pending_count,
        subject_denominator=subject_denominator,
        pending_paths=sorted(pending_paths),
    )
