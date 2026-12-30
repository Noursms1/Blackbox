"""Every bounded walk states its bound, and a walk that stops says it stopped.

The pattern is archify's (`modules/code-analysis/lib/pull-request-impact.mjs`):
a named `LIMITS` block, and an exhausted budget recorded as an explicit unknown
rather than as a short answer. The rule behind it is his own: a number that
describes a partial reading must not read as a whole one.

Two kinds of bound live here and they are not the same thing:

- **a walk bound** ends a search that could otherwise run forever or return an
  unbounded list: how far up a call chain is followed, how many paths to an entry
  point are reported. Reaching it does not make the answer wrong; it makes it a
  sample, and the row that was cut says so.
- **a run budget** bounds the size of tree a run will analyse at all. Reaching it
  is not a sample: the sections computed past it were not computed, and the
  report says which.

Nothing here caps a tree that would otherwise fit. A budget is a statement about
what this engine will claim, not a memory fix; where a pass could stop
materialising something instead, that is the fix and this is not.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Bound:
    """One named limit, what it bounds, and what reaching it costs the answer."""

    name: str
    value: int
    unit: str
    kind: str
    consequence: str


BOUNDS: dict[str, Bound] = {
    bound.name: bound
    for bound in (
        Bound(
            name="chain_depth",
            value=8,
            unit="calls",
            kind="walk",
            consequence=(
                "a caller further than this above the read is not followed, so an "
                "entry point beyond it is not named for that row"
            ),
        ),
        Bound(
            name="entry_points_per_read",
            value=5,
            unit="paths",
            kind="walk",
            consequence=(
                "the row names the first paths found and counts the rest as "
                "truncated rather than listing them"
            ),
        ),
        Bound(
            name="entry_paths_per_install",
            value=4,
            unit="paths",
            kind="walk",
            consequence=(
                "an install reached from more entry points than this is shown with "
                "the first ones; the row says how many were found"
            ),
        ),
        Bound(
            name="unresolved_callers_per_read",
            value=10,
            unit="rows",
            kind="walk",
            consequence=(
                "the unresolved callers named for a read are the first ones; the "
                "row carries the full count beside them"
            ),
        ),
        Bound(
            name="trace_events",
            value=200,
            unit="events",
            kind="walk",
            consequence=(
                "the waterfall shows the first events in the order recorded and the "
                "count beside it; the trace itself is unchanged"
            ),
        ),
        Bound(
            name="answer_sources",
            value=200,
            unit="sources",
            kind="walk",
            consequence=(
                "the answer numbers the first sources it cites and the report's own "
                "sections carry the rest; a panel never cites a number past this"
            ),
        ),
        Bound(
            name="perspective_sources",
            value=8,
            unit="sources",
            kind="walk",
            consequence=(
                "a perspective conclusion or panel cites the first locations found "
                "and says how many more the question matched; the count is printed "
                "beside the citation, so the citation is a sample and not the whole"
            ),
        ),
        Bound(
            name="rule_candidates",
            value=200,
            unit="candidates",
            kind="walk",
            consequence=(
                "the list shows the first candidates ordered by file and source, "
                "with the total and the omitted count declared beside it; it is not "
                "a sample of the rest"
            ),
        ),
        Bound(
            name="files",
            value=50_000,
            unit="files",
            kind="run",
            consequence=(
                "the run finished, but no run of this size has been measured: the "
                "memory and time in this report are not evidence about a tree this "
                "large, and a section that walks the whole tree may be incomplete"
            ),
        ),
        Bound(
            name="bytes",
            value=512 * 1024 * 1024,
            unit="bytes",
            kind="run",
            consequence=(
                "the run finished, but no run of this size has been measured: the "
                "memory and time in this report are not evidence about a tree this "
                "large"
            ),
        ),
        Bound(
            name="definitions",
            value=500_000,
            unit="definitions",
            kind="run",
            consequence=(
                "the run is refused at the first file that reached the bound: "
                "the definitions read so far are discarded, no section of the report "
                "describes this tree, and the verdict is cannot_determine - unless "
                "the budget is named in --allow-over-budget, which the report records"
            ),
        ),
        Bound(
            name="records",
            value=1_000_000,
            unit="records",
            kind="run",
            consequence=(
                "the run is refused at the first file that reached the bound: "
                "the dependency, finding and secret rows read so far are discarded, no "
                "section of the report describes this tree, and the verdict is "
                "cannot_determine - unless the budget is named in "
                "--allow-over-budget, which the report records"
            ),
        ),
    )
}


def value_of(name: str) -> int:
    """The limit itself, so a caller reads the number from one place."""

    return BOUNDS[name].value


@dataclass
class Limits:
    """What this run observed against each bound, and which bounds it reached."""

    observed: dict[str, int] = field(default_factory=dict)
    reached: dict[str, bool] = field(default_factory=dict)

    def observe(self, name: str, value: int) -> bool:
        """Record a measurement against a bound, and say whether it reached it."""

        bound = BOUNDS[name]
        value = int(value)
        previous = self.observed.get(name)
        if previous is None or value > previous:
            self.observed[name] = value
        hit = value >= bound.value
        if hit:
            self.reached[name] = True
        return hit

    def touch(self, name: str) -> bool:
        """Record that a bound was reached without a measurement (a walk stopped)."""

        self.reached[name] = True
        self.observed.setdefault(name, BOUNDS[name].value)
        return True

    def section(self) -> dict:
        """The section the report carries, one row per bound this run touched."""

        rows = []
        for name in sorted(self.observed):
            bound = BOUNDS[name]
            rows.append(
                {
                    "limit": name,
                    "value": bound.value,
                    "unit": bound.unit,
                    "kind": bound.kind,
                    "observed": self.observed[name],
                    "reached": bool(self.reached.get(name)),
                    "consequence": bound.consequence if self.reached.get(name) else "",
                }
            )
        return {
            "budgets": rows,
            "reached": sorted(name for name, hit in self.reached.items() if hit),
            "note": (
                "A bound that was reached is named here with what it cost the "
                "answer. A bound absent from this list was not measured by this "
                "run, which is not the same as being far from it."
            ),
        }
