"""A panel: a card that says more than a name and a detail line.

Some pictures need a box to carry its own facts: a load balancer's public
front end beside its back ends, with what must never happen under both; a
worker's pods stacked inside it; a control plane drawn as a hexagon and a
customer as an ellipse. A card becomes a panel when its element carries any
of these (all in ``attributes``, so a document needs no new fields):

- ``shape``: ``ellipse``, ``hexagon``, ``note`` (a folded corner),
  ``stadium`` (a person or a role, round-ended as in a context view) or
  ``external`` (a system outside the one drawn, double-bordered); the
  rectangle is the card's own shape.
- ``sections``: rows of cells, each ``{"title", "lines", "tone"}`` and an
  optional ``"meter": [value, of]`` (a value on a scale, drawn as dots),
  stacked under the heading; the cells of one row stand side by side.
- a detail with line breaks: one detail line per line.

``tone`` names a fill that means something (render-metrics.json ``tones``;
the legend says what), on a whole card or on one cell.

Python sizes a panel once, here; the editor draws the size it is given and
lays out its inside by the same rules (14-shapes.js ``panelLayout``), from
the same numbers (render-metrics.json ``panel``), so both renderers draw the
same picture. A plain card is no panel and draws exactly as it always has.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from . import metrics

#: The shapes a card may take besides its own rectangle.
SHAPES = ("rect", "ellipse", "hexagon", "note", "stadium", "external")
#: The shapes that keep a rectangle's room inside, so compartments fit.
BOXED = ("rect", "note", "external")
#: How far in from the outer border an external system's second border runs.
EXTERNAL_INSET = 3

_TEXT = metrics.text()
#: Width of a character, in em, of the face every label is set in.
ADVANCE = float(_TEXT["advance"])


@dataclass(frozen=True, slots=True)
class Cell:
    """One compartment: a title and lines, on its own tone or the card's."""

    title: str = ""
    lines: tuple[str, ...] = ()
    tone: str = ""
    #: A value on a scale, ``(value, of)``: ``of`` dots under the lines, the
    #: first ``value`` filled. None for a cell without one.
    meter: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class Panel:
    """What makes a card a panel; an empty one is a plain card."""

    shape: str = "rect"
    tone: str = ""
    sections: tuple[tuple[Cell, ...], ...] = ()
    #: The detail split into its lines; one line is a plain card's detail.
    detail_lines: tuple[str, ...] = ()
    #: A Box is one whatever it says: it has no artwork for a card to show.
    boxed: bool = False
    #: A review's marks, drawn as one line under the detail lines, centred:
    #: ``(role, value, word)`` for the quadrant tag then the status word
    #: (render-metrics.json ``review``). A panel's corner is its title's, or
    #: air on a round shape, so the marks get a line of their own.
    review: tuple[tuple[str, str, str], ...] = ()

    @property
    def review_text(self) -> str:
        return REVIEW_JOIN.join(word for _, _, word in self.review)

    @property
    def active(self) -> bool:
        # a tone alone makes one too: the box is filled with it
        return (
            self.boxed
            or self.shape != "rect"
            or bool(self.sections)
            or len(self.detail_lines) > 1
            or bool(self.tone)
        )


#: What separates the quadrant tag from the status word on a panel's line.
REVIEW_JOIN = " · "


def review_of(attributes: Mapping[str, Any], footnote: int = 0) -> tuple[tuple[str, str, str], ...]:
    """A review's marks as a panel draws them: the quadrant tag, then the
    status word, each ``(role, value, word)``."""
    out: list[tuple[str, str, str]] = []
    if footnote:
        out.append(("evidence", str(footnote), f"[{footnote}]"))
    replicas = attributes.get("replicas")
    if isinstance(replicas, int) and not isinstance(replicas, bool) and replicas > 1:
        out.append(("replicas", str(replicas), f"\u00d7{replicas}"))
    quadrant = str(attributes.get("quadrant") or "").strip()
    if quadrant:
        out.append(("quadrant", quadrant, quadrant))
    status = str(attributes.get("status") or "").strip().casefold()
    marks = metrics.review().marks
    if status in marks:
        out.append(("status", status, marks[status].label))
    return tuple(out)


def tone_names() -> tuple[str, ...]:
    return tuple(metrics.tones())


def check_tone(tone: str, where: str) -> str:
    """The tone, or a ValueError naming the ones there are."""
    if tone and tone not in metrics.tones():
        raise ValueError(f"{where}: unknown tone {tone!r}; use one of {', '.join(tone_names())}")
    return tone


#: The longest scale a meter draws: past it the dots stop reading as a count.
METER_MOST = 10


def check_meter(value: Any, where: str) -> tuple[int, int] | None:
    """A cell's meter as ``(value, of)``, or a ValueError saying what is wrong."""
    if value is None:
        return None
    if (
        not isinstance(value, Sequence)
        or isinstance(value, str)
        or len(value) != 2
        or not all(isinstance(part, int) and not isinstance(part, bool) for part in value)
    ):
        raise ValueError(f"{where}: a meter is [value, of], two whole numbers")
    amount, scale = value
    if not 1 <= scale <= METER_MOST or not 0 <= amount <= scale:
        raise ValueError(
            f"{where}: a meter is 0 to its scale, on a scale of 1 to {METER_MOST}; got {amount} of {scale}"
        )
    return amount, scale


def cells_of(value: Any, where: str = "sections") -> tuple[tuple[Cell, ...], ...]:
    """The rows a document's ``sections`` attribute holds, checked."""
    if not value:
        return ()
    if not isinstance(value, Sequence) or isinstance(value, str):
        raise ValueError(f"{where}: a list of rows, each a list of cells")
    rows: list[tuple[Cell, ...]] = []
    for row in value:
        if not isinstance(row, Sequence) or isinstance(row, str) or not row:
            raise ValueError(f"{where}: each row is a non-empty list of cells")
        cells = []
        for cell in row:
            if not isinstance(cell, Mapping):
                raise ValueError(f"{where}: a cell is a mapping of title, lines and tone")
            lines = cell.get("lines") or ()
            if isinstance(lines, str):
                lines = (lines,)
            cells.append(
                Cell(
                    title=str(cell.get("title") or ""),
                    lines=tuple(str(line) for line in lines),
                    tone=check_tone(str(cell.get("tone") or ""), where),
                    meter=check_meter(cell.get("meter"), where),
                )
            )
        rows.append(tuple(cells))
    return tuple(rows)


def panel_of(
    attributes: Mapping[str, Any], detail: str, *, boxed: bool = False, footnote: int = 0
) -> Panel:
    """The panel an element's attributes describe (inactive for a plain card).

    ``boxed`` is a Box's: a panel even when it says only a name and a line.
    """
    shape = str(attributes.get("shape") or "rect")
    if shape not in SHAPES:
        raise ValueError(f"unknown shape {shape!r}; use one of {', '.join(SHAPES)}")
    sections = cells_of(attributes.get("sections"))
    if sections and shape not in BOXED:
        raise ValueError(f"a {shape} carries no compartments; only {' and '.join(BOXED)} do")
    return Panel(
        shape=shape,
        tone=check_tone(str(attributes.get("tone") or ""), "tone"),
        sections=sections,
        detail_lines=tuple(line for line in detail.split("\n")) if detail else (),
        boxed=boxed,
        review=review_of(attributes, footnote),
    )


# --------------------------------------------------------------------- sizes


def _text(text: str, size: float, advance: float | None = None) -> float:
    """How wide a line is drawn: per character, at the face's advance."""
    return len(text) * (advance if advance is not None else size * ADVANCE)


def meter_width(meter: tuple[int, int] | None) -> float:
    """How wide a meter's dots are drawn, gaps included; 0 without one."""
    if meter is None:
        return 0.0
    P = metrics.panel()
    return meter[1] * P.meter_dot + (meter[1] - 1) * P.meter_gap


def cell_need(cell: Cell) -> float:
    """How wide a cell's own text asks it to be, in whole pixels, so its
    floored share of a row is never a fraction short of it."""
    P = metrics.panel()
    widest = max(
        [_text(cell.title, P.cell_title_size), meter_width(cell.meter)]
        + [_text(line, 0, P.cell_advance) for line in cell.lines]
    )
    return math.ceil(widest + 2 * P.cell_pad_x)


def cell_height(cell: Cell) -> float:
    P = metrics.panel()
    return (
        2 * P.cell_pad_y
        + (P.cell_title_line if cell.title else 0)
        + len(cell.lines) * P.cell_line
        + (P.meter_line if cell.meter else 0)
    )


def meter_dots(
    meter: tuple[int, int], middle: float, top: float
) -> list[tuple[float, float, bool]]:
    """Each dot of a meter drawn centred on ``middle`` in the line box that
    starts at ``top``: its centre and whether it is filled."""
    P = metrics.panel()
    left = middle - meter_width(meter) / 2 + P.meter_dot / 2
    y = top + P.meter_line / 2
    return [
        (left + index * (P.meter_dot + P.meter_gap), y, index < meter[0])
        for index in range(meter[1])
    ]


def row_height(row: Sequence[Cell]) -> float:
    return max(cell_height(cell) for cell in row)


def heading_height(panel: Panel) -> float:
    P = metrics.panel()
    lines = len(panel.detail_lines) + (1 if panel.review else 0)
    return P.pad_top + P.title_line + lines * P.detail_line + P.pad_bottom


def side_insets(panel: Panel) -> tuple[float, float]:
    """How much wider and taller the shape is than the room inside it."""
    P = metrics.panel()
    if panel.shape == "ellipse":
        return P.ellipse_pad, P.ellipse_pad_y
    if panel.shape in ("hexagon", "stadium"):
        return P.hex_inset, 0.0
    return 0.0, 0.0


def icon_lane(has_icon: bool) -> float:
    P = metrics.panel()
    return P.icon_x + P.icon if has_icon else 0.0


def size(name: str, panel: Panel, has_icon: bool) -> tuple[int, int]:
    """The width and height a panel is drawn at, on the 4 px grid."""
    P = metrics.panel()
    inset_x, inset_y = side_insets(panel)
    heading = max(
        [_text(name, P.title_size)]
        + [_text(line, 0, P.detail_advance) for line in panel.detail_lines]
        + ([_text(panel.review_text, 0, P.detail_advance)] if panel.review else [])
    )
    need = heading + 2 * (P.pad_x + icon_lane(has_icon))
    for row in panel.sections:
        need = max(need, sum(cell_need(cell) for cell in row))
    width = min(P.max_width, max(P.min_width, need + 2 * inset_x))
    height = heading_height(panel) + sum(row_height(row) for row in panel.sections) + 2 * inset_y
    return math.ceil(width / 4) * 4, math.ceil(height / 4) * 4


def cell_widths(row: Sequence[Cell], width: float) -> list[float]:
    """Each cell's share of a row ``width`` wide: floored, the last cell
    taking what is left (14-shapes.js does the same).

    The cells of a row share it equally, so a two-cell row splits down the
    middle and the same row in cards side by side lines up whatever its
    cells say. Only when an equal share would cut a cell's text does each
    cell take a share by what its text needs instead."""
    needs = [cell_need(cell) for cell in row]
    equal: list[float] = [math.floor(width / len(row) + 1e-9)] * (len(row) - 1)
    equal.append(width - sum(equal))
    if all(share >= need for share, need in zip(equal, needs, strict=True)):
        return equal
    total = sum(needs)
    shares = [math.floor(need * width / total + 1e-9) for need in needs[:-1]]
    return [*shares, width - sum(shares)]


def baseline(top: float, line: float, size: float) -> float:
    """Where a line's text sits in its line box."""
    return top + line / 2 + size * 0.35


def fit(text: str, room: float, advance: float) -> str:
    """The text, cut with an ellipsis where it would overrun ``room``."""
    budget = max(1, math.floor(room / advance + 1e-9))
    return text if len(text) <= budget else text[: budget - 1] + "…"
