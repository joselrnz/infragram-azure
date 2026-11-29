"""Marks where unrelated wires cross, on final wire paths, without changing connectivity.

Two styles. ``gap``, the house default: where two wires cross, the one drawn
later breaks for ``router.crossing_gap`` px either side of the other wire's
stroke -- a line jump, the way draw.io draws ``jumpStyle=gap`` (a jump goes on
the edge in front). ``bridge``: horizontal wires hop upward and vertical
wires are masked at the arc's crown. Either way the marks are masks, so they
keep transparent exports transparent and do not depend on paint order or
theme. The editor's crossingPlan in 12-routing.js follows this same policy.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from . import arrowheads, metrics
from .routing import Rect

_NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][-+]?\d+)?")
_COMMAND = re.compile(r"([MLQHV])([^MLQHV]*)")


@dataclass(frozen=True)
class Segment:
    wire: int
    start: int
    end: int
    a: tuple[float, float]
    b: tuple[float, float]


def _segments(path: str, wire: int) -> list[Segment]:
    # The renderers emit absolute M/L/Q/H/V. Never reinterpret another path.
    if set(re.findall(r"[A-Za-z]", path)) - set("MLQHVeE"):
        return []
    point = (0.0, 0.0)
    segments = []
    for match in _COMMAND.finditer(path):
        values = [float(number) for number in _NUMBER.findall(match[2])]
        if not values:
            continue
        end = (
            (values[0], point[1])
            if match[1] == "H"
            else (point[0], values[0])
            if match[1] == "V"
            else (values[-2], values[-1])
        )
        if match[1] in "LHV" and (point[0] == end[0] or point[1] == end[1]):
            segments.append(Segment(wire, match.start(), match.end(), point, end))
        point = end
    return segments


def gap_plan(
    wires: Sequence[tuple[str, float]],
) -> tuple[list[str], dict[int, list[tuple[float, ...]]], dict[int, int]]:
    """Paths (unchanged), gap mask rectangles ``(x, y, width, height)`` and
    gap counts, indexed by wire.

    At every strict interior crossing of a level and an upright run of two
    wires, the wire drawn later (the higher index) breaks: its stroke is
    masked ``crossing_gap`` px either side of the earlier wire's stroke. A
    crossing counts only where the gap clears the broken run's ends by a
    pixel -- and by an arrowhead's shaft at either end of the wire, where it
    meets a card -- and the earlier wire runs on past it by the broken
    stroke's half width: a wire that ends on another, or turns where it
    meets it, is a junction and is left whole. Shared runs (both level, or
    both upright) are never crossings.
    """
    gap = metrics.load().router.crossing_gap
    shaft = arrowheads.shaft()
    segments = [
        segment for index, (path, _) in enumerate(wires) for segment in _segments(path, index)
    ]
    # the first and last run of each wire meet its cards
    ends: dict[int, tuple[Segment, Segment]] = {}
    for segment in segments:
        first, last = ends.get(segment.wire, (segment, segment))
        ends[segment.wire] = (first, segment)
    horizontal = [segment for segment in segments if segment.a[1] == segment.b[1]]
    vertical = [segment for segment in segments if segment.a[0] == segment.b[0]]
    masks: dict[int, list[tuple[float, ...]]] = {}
    counts: dict[int, int] = {}
    for h in horizontal:
        for v in vertical:
            if h.wire == v.wire:
                continue
            x, y = v.a[0], h.a[1]
            broken, over = (h, v) if h.wire > v.wire else (v, h)
            along = 0 if broken is h else 1
            at = (x, y)[along]
            reach = wires[over.wire][1] / 2 + gap
            low = min(broken.a[along], broken.b[along])
            high = max(broken.a[along], broken.b[along])
            first, last = ends[broken.wire]
            near_low = reach + 1 + (shaft if _meets_card(broken, low, along, first, last) else 0)
            near_high = reach + 1 + (shaft if _meets_card(broken, high, along, first, last) else 0)
            if not low + near_low < at < high - near_high:
                continue
            across = 1 - along
            cross_at = (x, y)[across]
            side = wires[broken.wire][1] / 2 + 1
            if not (
                min(over.a[across], over.b[across]) + side
                < cross_at
                < max(over.a[across], over.b[across]) - side
            ):
                continue
            if broken is h:
                rect = (x - reach, y - side, 2 * reach, 2 * side)
            else:
                rect = (x - side, y - reach, 2 * side, 2 * reach)
            masks.setdefault(broken.wire, []).append(rect)
            counts[broken.wire] = counts.get(broken.wire, 0) + 1
    return [path for path, _ in wires], masks, counts


def _meets_card(segment: Segment, value: float, along: int, first: Segment, last: Segment) -> bool:
    """Is ``value``, one end of ``segment`` along its axis, an end of the whole
    wire, where the wire meets a card and may carry a head?"""
    if segment == first and abs(first.a[along] - value) < 0.01:
        return True
    return segment == last and abs(last.b[along] - value) < 0.01


def crossing_plan(
    wires: Sequence[tuple[str, float]], obstacles: Sequence[Rect] = (), style: str = "bridge"
) -> tuple[list[str], dict[int, list[tuple[float, ...]]], dict[int, int]]:
    """Paths, underpass masks, and bridge counts, indexed by wire.

    ``style="gap"`` is :func:`gap_plan`. A bridge: only strict interior
    crossings count. Leave room off bends and arrowheads, avoid
    nodes/captions/frame titles, and decline crowded crossings rather than
    adding marks that touch. Unsupported and nonorthogonal paths stay put.
    Bridge masks are circles ``(x, y, r)``.
    """
    if style == "gap":
        return gap_plan(wires)
    radius = metrics.load().router.crossing_radius
    padding = metrics.load().router.crossing_clearance
    segments = [
        segment for index, (path, _) in enumerate(wires) for segment in _segments(path, index)
    ]
    horizontal = [segment for segment in segments if segment.a[1] == segment.b[1]]
    vertical = [segment for segment in segments if segment.a[0] == segment.b[0]]
    hits: dict[Segment, list[tuple[float, float, float, int]]] = {}
    for h in horizontal:
        for v in vertical:
            if h.wire == v.wire:
                continue
            x, y = v.a[0], h.a[1]
            cut = max(2.5, (wires[h.wire][1] + wires[v.wire][1]) / 2 + 1)
            clearance = radius + max(cut + padding, arrowheads.shaft())
            if not (
                min(h.a[0], h.b[0]) + clearance < x < max(h.a[0], h.b[0]) - clearance
                and min(v.a[1], v.b[1]) + clearance < y < max(v.a[1], v.b[1]) - clearance
            ):
                continue
            reach = Rect(
                x - radius - padding,
                y - radius - cut - padding,
                x + radius + padding,
                y + cut + padding,
            )
            if reach.left < 0 or reach.top < 0:
                continue
            if any(
                reach.left < box.right
                and reach.right > box.left
                and reach.top < box.bottom
                and reach.bottom > box.top
                for box in obstacles
            ):
                continue
            # Another run in the arc's band would create a false junction.
            if any(
                s != h
                and s != v
                and (min(s.a[0], s.b[0]) < reach.right and max(s.a[0], s.b[0]) > reach.left)
                and (min(s.a[1], s.b[1]) < reach.bottom and max(s.a[1], s.b[1]) > reach.top)
                for s in segments
            ):
                continue
            hits.setdefault(h, []).append((x, y, cut, v.wire))
    paths = [path for path, _ in wires]
    masks: dict[int, list[tuple[float, ...]]] = {}
    counts: dict[int, int] = {}
    replacements: dict[int, list[tuple[int, int, str]]] = {}
    for segment, candidates in hits.items():
        chosen: list[tuple[float, float, float, int]] = []
        for hit in sorted(candidates):
            if not chosen or hit[0] - chosen[-1][0] > 2 * (radius + hit[2] + padding):
                chosen.append(hit)
        direction = 1 if segment.b[0] > segment.a[0] else -1
        parts = []
        for x, y, cut, under in sorted(chosen, reverse=direction < 0):
            parts.append(
                f"L{x - direction * radius:g},{y:g} A{radius:g},{radius:g} 0 0 "
                f"{1 if direction > 0 else 0} {x + direction * radius:g},{y:g}"
            )
            masks.setdefault(under, []).append((x, y - radius, cut))
            counts[segment.wire] = counts.get(segment.wire, 0) + 1
        parts.append(f"L{segment.b[0]:g},{segment.b[1]:g} ")
        replacements.setdefault(segment.wire, []).append(
            (segment.start, segment.end, " ".join(parts))
        )
    for index, edits in replacements.items():
        for start, end, text in sorted(edits, reverse=True):
            paths[index] = paths[index][:start] + text + paths[index][end:]
    return paths, masks, counts
