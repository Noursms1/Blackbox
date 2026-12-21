"""Two graphs, drawn into the page as SVG, with no script and no network.

A reader who has to open a JSON file to see who calls whom has not been shown
anything. The page therefore carries the graphs itself: static SVG, generated
with the report, so it renders in any browser, offline, with no script from a
third party running beside a client's source code.

The layout is deliberately plain: one column of sources, one column of targets,
straight lines between them. It is a diagram of a relation, not a picture of a
program, and a plain layout that a reader can follow beats a clever one that
hides which line means what.
"""

from __future__ import annotations

from typing import Any, Iterable
from xml.sax.saxutils import escape

COLUMN_WIDTH = 360
ROW_HEIGHT = 26
PADDING = 16
NODE_WIDTH = 320


def _short(value: str, limit: int = 46) -> str:
    """Keep the end of a name, which is the part that tells two names apart.

    A qualified name shares its prefix with every name beside it, so cutting the
    tail off leaves a column of identical labels. The last segment is what the
    reader is looking for, so the cut happens at the front.
    """

    if len(value) <= limit:
        return value
    return "…" + value[-(limit - 1):]


def _spread(pairs: list[tuple[str, str]], limit: int) -> list[tuple[str, str]]:
    """Take the drawing's edges one per source at a time, not the first N.

    The engine emits edges file by file, so "the first sixty" is one file's
    neighbourhood: a wall of boxes with the same caller and no visible shape.
    Taking one edge from each source before taking a second from any of them
    keeps the drawing a picture of the tree. The order stays deterministic.
    """

    buckets: dict[str, list[tuple[str, str]]] = {}
    order: list[str] = []
    for source, target in pairs:
        if source not in buckets:
            buckets[source] = []
            order.append(source)
        buckets[source].append((source, target))

    shown: list[tuple[str, str]] = []
    depth = 0
    while len(shown) < limit:
        added = False
        for source in order:
            bucket = buckets[source]
            if depth < len(bucket):
                shown.append(bucket[depth])
                added = True
                if len(shown) >= limit:
                    break
        if not added:
            break
        depth += 1
    return shown


def _column(nodes: list[str], x: int, height: int) -> tuple[str, dict[str, float]]:
    positions: dict[str, float] = {}
    parts: list[str] = []
    for index, node in enumerate(nodes):
        y = PADDING + index * ROW_HEIGHT
        positions[node] = y + ROW_HEIGHT / 2
        parts.append(
            f'<rect x="{x}" y="{y}" width="{NODE_WIDTH}" height="{ROW_HEIGHT - 6}" '
            f'rx="3" fill="#f4f6f8" stroke="#9aa5b1"/>'
        )
        parts.append(
            f'<text x="{x + 8}" y="{y + 15}" font-family="monospace" font-size="11" '
            f'fill="#1f2933">{escape(_short(node))}</text>'
        )
    return "".join(parts), positions


def render(
    edges: Iterable[tuple[str, str]],
    *,
    max_edges: int = 60,
    max_nodes: int = 40,
) -> tuple[str, int, int]:
    """An SVG of the relation, and how many edges and nodes it actually shows."""

    pairs = [(str(source), str(target)) for source, target in edges if source and target]
    shown = _spread(pairs, max_edges)

    sources: list[str] = []
    targets: list[str] = []
    for source, target in shown:
        if source not in sources:
            sources.append(source)
        if target not in targets and target not in sources:
            targets.append(target)

    # A node that is both a caller and a callee stays on the left, where its
    # outgoing edges start; the diagram is about direction, not about ranking.
    overflow = len(sources) + len(targets) - max_nodes
    if overflow > 0:
        keep = max(1, max_nodes // 2)
        sources, targets = sources[:keep], targets[: max(1, max_nodes - keep)]
        shown = [
            (source, target)
            for source, target in shown
            if source in sources and (target in targets or target in sources)
        ]

    rows = max(len(sources), len(targets), 1)
    height = PADDING * 2 + rows * ROW_HEIGHT
    width = PADDING * 2 + COLUMN_WIDTH * 2

    left, left_y = _column(sources, PADDING, height)
    right, right_y = _column(targets, PADDING + COLUMN_WIDTH, height)

    lines: list[str] = []
    for source, target in shown:
        y1 = left_y.get(source)
        y2 = right_y.get(target) if target in right_y else left_y.get(target)
        if y1 is None or y2 is None:
            continue
        x1 = PADDING + NODE_WIDTH
        x2 = PADDING + COLUMN_WIDTH if target in right_y else PADDING + NODE_WIDTH
        lines.append(
            f'<path d="M{x1} {y1:.1f} C{x1 + 30} {y1:.1f}, {x2 - 30} {y2:.1f}, {x2} {y2:.1f}" '
            f'fill="none" stroke="#52606d" stroke-width="1"/>'
        )
        if x2 == x1:
            lines.append(
                f'<path d="M{x1} {y1:.1f} C{x1 + 60} {y1:.1f}, {x2 + 60} {y2:.1f}, {x2} {y2:.1f}" '
                f'fill="none" stroke="#9aa5b1" stroke-width="1" stroke-dasharray="3 2"/>'
            )

    svg = (
        f'<svg viewBox="0 0 {width} {height}" '
        f'width="100%" role="img" style="max-width:{width}px;background:#fff">'
        + "".join(lines)
        + left
        + right
        + "</svg>"
    )
    return svg, len(shown), len(sources) + len(targets)
