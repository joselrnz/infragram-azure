"""What the class and entity-relationship diagrams share: the house look, a
layered layout for boxes joined by lines, and the ends a line can carry.

The look is an architecture picture's: the Inter face embedded, near-black
ink, a slate line colour, quiet borders, a paper-coloured ground under every
label so no line runs through the words, and a title and description above
the drawing. The layout ranks boxes top to bottom along the lines that order
them (a parent class above its children, the "one" side of a relationship
above the "many"), orders each rank to keep lines short, and joins boxes with
straight lines from border to border.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from html import escape

__all__ = [
    "BORDER",
    "CARD",
    "FONT",
    "INK",
    "LINE",
    "MUTED",
    "PAPER",
    "QUIET",
    "Box",
    "Link",
    "clip",
    "end_mark",
    "line_swatch",
    "ground",
    "layered",
    "page",
    "text",
    "width",
]

FONT = "'Inter', sans-serif"
INK = "#16191f"
MUTED = "#4a5568"
QUIET = "#5b6472"
LINE = "#5b6b82"
BORDER = "#9aa3ae"
PAPER = "#ffffff"
CARD = "#f7f8fa"
ADVANCE = 0.58  # a character's width in em, the face's average

MARGIN = 40
RANK_GAP = 84
BOX_GAP = 56


def width(value: str, size: float) -> float:
    """How wide ``value`` sets at ``size``, by the face's average advance."""
    return len(value) * size * ADVANCE


def text(
    x: float,
    y: float,
    value: str,
    size: float,
    *,
    ink: str = INK,
    weight: int = 400,
    anchor: str = "start",
    italic: bool = False,
    mono: bool = False,
) -> str:
    style = ' font-style="italic"' if italic else ""
    face = "'Geist Mono', ui-monospace, monospace" if mono else FONT
    return (
        f'<text x="{x:g}" y="{y:g}" fill="{ink}" font-size="{size:g}" font-weight="{weight}" '
        f'font-family="{face}" text-anchor="{anchor}"{style}>{escape(value)}</text>'
    )


def ground(x: float, baseline: float, value: str, size: float, anchor: str = "middle") -> str:
    """A paper-coloured box behind a label, so a line stops at the words."""
    w = width(value, size) + 8
    left = x - 4 if anchor == "start" else x - w / 2 if anchor == "middle" else x - w + 4
    return (
        f'<rect data-ground="" x="{left:g}" y="{baseline - size:g}" width="{w:g}" '
        f'height="{size + 5:g}" fill="{PAPER}"/>'
    )


@dataclass
class Box:
    """A box the layout places: its id and size; ``x``, ``y`` once placed."""

    id: str
    w: float
    h: float
    x: float = 0.0
    y: float = 0.0
    rank: int = 0

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


@dataclass
class Link:
    """A line the layout orders boxes by: ``upper`` ranks above ``lower``."""

    upper: str
    lower: str
    rank: bool = True
    extra: dict = field(default_factory=dict)


def _ranks(ids: Sequence[str], links: Iterable[Link]) -> dict[str, int]:
    """Longest path from the boxes nothing is above, cycles broken."""
    below: dict[str, list[str]] = {i: [] for i in ids}
    above: dict[str, int] = dict.fromkeys(ids, 0)
    for link in links:
        if link.rank and link.upper != link.lower:
            below[link.upper].append(link.lower)
            above[link.lower] += 1
    rank = dict.fromkeys(ids, 0)
    state: dict[str, int] = {}

    def visit(node: str, depth: int, path: set[str]) -> None:
        if depth <= rank[node] and node in state:
            return
        rank[node] = max(rank[node], depth)
        state[node] = 1
        for child in below[node]:
            if child not in path:  # a cycle: the line back up is not followed
                visit(child, depth + 1, path | {child})

    for node in ids:
        if above[node] == 0:
            visit(node, 0, {node})
    for node in ids:
        if node not in state:
            visit(node, 0, {node})
    return rank


def layered(boxes: list[Box], links: list[Link], top: float) -> tuple[float, float]:
    """Places ``boxes`` in ranks from ``top``: returns the drawing's width and
    bottom. Each rank is ordered by where its neighbours above stand, then
    centred on the widest rank."""
    by_id = {b.id: b for b in boxes}
    rank = _ranks([b.id for b in boxes], links)
    rows: dict[int, list[Box]] = {}
    for b in boxes:  # boxes keep the order written within a rank to start
        b.rank = rank[b.id]
        rows.setdefault(b.rank, []).append(b)
    order = sorted(rows)
    neighbours: dict[str, list[str]] = {b.id: [] for b in boxes}
    for link in links:
        neighbours[link.upper].append(link.lower)
        neighbours[link.lower].append(link.upper)
    position: dict[str, float] = {}
    for _ in range(2):  # two sweeps of the barycentre heuristic
        for r in order:
            row = rows[r]
            for i, b in enumerate(row):
                position.setdefault(b.id, i)
            if r != order[0]:

                def weight(b: Box, here: int = r) -> float:
                    seen = [position[n] for n in neighbours[b.id] if by_id[n].rank < here]
                    return sum(seen) / len(seen) if seen else position[b.id]

                row.sort(key=weight)
            for i, b in enumerate(row):
                position[b.id] = i
    widths = {r: sum(b.w for b in rows[r]) + BOX_GAP * (len(rows[r]) - 1) for r in order}
    full = max(widths.values(), default=0)
    y = top
    for r in order:
        x = MARGIN + (full - widths[r]) / 2
        for b in rows[r]:
            b.x, b.y = x, y
            x += b.w + BOX_GAP
        y += max(b.h for b in rows[r]) + RANK_GAP
    return full + 2 * MARGIN, y - RANK_GAP


def clip(box: Box, toward: tuple[float, float]) -> tuple[float, float]:
    """Where the line from ``box``'s centre toward a point leaves its border."""
    dx, dy = toward[0] - box.cx, toward[1] - box.cy
    if dx == 0 and dy == 0:
        return box.cx, box.cy
    scale = min(
        (box.w / 2) / abs(dx) if dx else math.inf,
        (box.h / 2) / abs(dy) if dy else math.inf,
    )
    return box.cx + dx * scale, box.cy + dy * scale


Point = tuple[float, float]


def _crosses(p: Point, q: Point, box: Box, pad: float = 6.0) -> bool:
    """Whether the segment ``p``-``q`` passes through ``box`` (grown by ``pad``)."""
    lo, hi = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for delta, start, low, high in (
        (dx, p[0], box.x - pad, box.x + box.w + pad),
        (dy, p[1], box.y - pad, box.y + box.h + pad),
    ):
        if delta == 0:
            if not low <= start <= high:
                return False
            continue
        t1, t2 = (low - start) / delta, (high - start) / delta
        lo, hi = max(lo, min(t1, t2)), min(hi, max(t1, t2))
        if lo > hi:
            return False
    return True


def route(a: Box, b: Box, boxes: Iterable[Box]) -> list[Point]:
    """The line from ``a`` to ``b``: straight between the centres when no other
    box stands in the way; else the shortest clear line between the edges the
    two boxes face each other with; else an elbow through the gap between
    their ranks."""
    if a is b:  # a box to itself (a tree's parent, a manager): a loop off its right side
        reach = min(BOX_GAP / 2, 28.0)
        top, bottom = a.y + a.h * 0.35, a.y + a.h * 0.65
        right = a.x + a.w
        return [(right, top), (right + reach, top), (right + reach, bottom), (right, bottom)]
    others = [o for o in boxes if o is not a and o is not b]

    def clear(points: list[Point]) -> bool:
        return not any(
            _crosses(p, q, o) for p, q in zip(points, points[1:], strict=False) for o in others
        )

    straight = [clip(a, (b.cx, b.cy)), clip(b, (a.cx, a.cy))]
    if clear(straight):
        return straight
    fractions = (0.5, 0.3, 0.7, 0.15, 0.85)
    if a.y + a.h <= b.y or b.y + b.h <= a.y:  # one above the other
        down = a.y < b.y
        ay, by = (a.y + a.h, b.y) if down else (a.y, b.y + b.h)
        starts = [(a.x + a.w * f, ay) for f in fractions]
        ends = [(b.x + b.w * f, by) for f in fractions]
    else:  # side by side
        right = a.x < b.x
        ax, bx = (a.x + a.w, b.x) if right else (a.x, b.x + b.w)
        starts = [(ax, a.y + a.h * f) for f in fractions]
        ends = [(bx, b.y + b.h * f) for f in fractions]
    pairs = sorted(((s, e) for s in starts for e in ends), key=lambda se: math.dist(se[0], se[1]))
    for s, e in pairs:
        if clear([s, e]):
            return [s, e]
    s, e = starts[0], ends[0]
    if s[0] == e[0] or s[1] == e[1]:
        return [s, e]
    if a.y + a.h <= b.y or b.y + b.h <= a.y:
        mid = (s[1] + e[1]) / 2
        return [s, (s[0], mid), (e[0], mid), e]
    mid = (s[0] + e[0]) / 2
    return [s, (mid, s[1]), (mid, e[1]), e]


def polyline(points: list[Point], dash: str = "") -> str:
    """The SVG for a routed line."""
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    if len(points) == 2:
        (x1, y1), (x2, y2) = points
        return (
            f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" '
            f'stroke="{LINE}" stroke-width="1.5"{dash_attr}/>'
        )
    path = " ".join(f"{x:g},{y:g}" for x, y in points)
    return (
        f'<polyline points="{path}" fill="none" stroke="{LINE}" stroke-width="1.5" '
        f'stroke-linejoin="round"{dash_attr}/>'
    )


def label_point(points: list[Point]) -> Point:
    """The middle of the route's longest segment: where its label sits."""
    p, q = max(zip(points, points[1:], strict=False), key=lambda pq: math.dist(*pq))
    return (p[0] + q[0]) / 2, (p[1] + q[1]) / 2


def line_swatch(dash: str, end: str | None, start: str | None = None):
    """A legend swatch: a short line with ``end`` at its right and ``start``
    at its left, as :func:`end_mark` draws them."""

    def draw(x: float, y: float) -> str:
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        out = (
            f'<line x1="{x:g}" y1="{y:g}" x2="{x + 36:g}" y2="{y:g}" stroke="{LINE}" '
            f'stroke-width="1.5"{dash_attr}/>'
        )
        if end:
            out += end_mark(end, (x + 36, y), (x, y))
        if start:
            out += end_mark(start, (x, y), (x + 36, y))
        return out

    return draw


def end_mark(kind: str, tip: tuple[float, float], back: tuple[float, float]) -> str:
    """The mark at a line's end, ``tip`` on the box border, ``back`` the other
    end: an open arrow, a hollow triangle (inherits, realizes), a filled or
    hollow diamond (composition, aggregation), or a crow's-foot cardinality
    (``one``, ``zero-or-one``, ``one-or-more``, ``zero-or-more``)."""
    x, y = tip
    angle = math.atan2(back[1] - y, back[0] - x)
    ux, uy = math.cos(angle), math.sin(angle)  # along the line, away from the box
    px, py = -uy, ux  # across it

    def at(along: float, across: float) -> str:
        return f"{x + ux * along + px * across:g},{y + uy * along + py * across:g}"

    stroke = f'stroke="{LINE}" stroke-width="1.5"'
    if kind == "arrow":
        return f'<path d="M{at(11, -5)} L{at(0, 0)} L{at(11, 5)}" fill="none" {stroke} stroke-linejoin="round"/>'
    if kind == "triangle":
        return f'<path d="M{at(0, 0)} L{at(14, -7)} L{at(14, 7)} Z" fill="{PAPER}" {stroke}/>'
    if kind in ("diamond", "diamond-hollow"):
        fill = LINE if kind == "diamond" else PAPER
        return f'<path d="M{at(0, 0)} L{at(9, -5)} L{at(18, 0)} L{at(9, 5)} Z" fill="{fill}" {stroke}/>'
    parts = []
    if kind in ("one", "zero-or-one"):
        parts.append(f'<path d="M{at(8, -6)} L{at(8, 6)}" {stroke}/>')
        if kind == "one":
            parts.append(f'<path d="M{at(13, -6)} L{at(13, 6)}" {stroke}/>')
    if kind in ("one-or-more", "zero-or-more"):
        parts.append(f'<path d="M{at(0, -7)} L{at(10, 0)} L{at(0, 7)}" fill="none" {stroke}/>')
        if kind == "one-or-more":
            parts.append(f'<path d="M{at(14, -6)} L{at(14, 6)}" {stroke}/>')
    if kind in ("zero-or-one", "zero-or-more"):
        cx, cy = x + ux * 19, y + uy * 19
        parts.append(f'<circle cx="{cx:g}" cy="{cy:g}" r="4" fill="{PAPER}" {stroke}/>')
    return "".join(parts)


def _wrap(value: str, room: float, size: float) -> list[str]:
    lines = [""]
    for word in value.split():
        trial = f"{lines[-1]} {word}".strip()
        if width(trial, size) > room and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = trial
    return [line for line in lines if line]


def page(
    title: str,
    description: str,
    body_width: float,
    draw,
    *,
    title_block: bool = True,
    legend: Sequence[tuple[Callable[[float, float], str], str]] = (),
    kind: str,
) -> str:
    """A standalone SVG: the title block, then ``draw(top)`` -- which returns
    the drawing's parts and its bottom -- then a legend row of ``(swatch,
    words)``, each swatch drawn by ``swatch(x, y)``, its faces embedded."""
    from ..catalog.fonts import font_css_for

    parts: list[str] = []
    y = MARGIN
    if title_block:
        parts.append(text(MARGIN, y + 20, title, 20, weight=600))
        y += 30
        for line in _wrap(description, max(body_width - 2 * MARGIN, 320), 13):
            y += 18
            parts.append(text(MARGIN, y, line, 13, ink=MUTED))
        y += 24
    drawn, bottom = draw(y)
    parts += drawn
    full = body_width
    if legend:
        y = bottom + 36
        x: float = MARGIN
        row = ['<g data-legend-strip="">']
        for swatch, words in legend:
            row.append(swatch(x, y))
            row.append(text(x + 48, y + 4, words, 11, ink=MUTED))
            x += 48 + width(words, 11) + 32
        row.append("</g>")
        parts += row
        full = max(full, x + MARGIN)
        bottom = y + 8
    height = bottom + MARGIN
    svg = "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {full:g} {height:g}" '
            f'width="{full:g}" height="{height:g}" role="img" aria-label="{escape(title, quote=True)}" '
            f'data-infragram-{kind}="true">',
            f"<title>{escape(title)}</title>",
            f'<rect width="{full:g}" height="{height:g}" fill="{PAPER}"/>',
            *parts,
            "</svg>",
        ]
    )
    css = font_css_for(svg)
    if css:
        svg = svg.replace("<title>", f'<style type="text/css">{css}</style>\n<title>', 1)
    return svg + "\n"
