"""Class diagrams and schemas as draw.io files (``.drawio``), laid out as the
picture is.

Every box stands where the SVG puts it and every line takes the SVG's route,
its ends pinned to the spots it leaves and meets its boxes at, so draw.io
opens the drawing as drawn and keeps editing it from there. A class is a
draw.io swimlane (its stereotype, name and quadrant tag in the header) holding
a cell per attribute and method row; a table is a swimlane holding its
columns, each as a type, a name and its keys. Lines use draw.io's own UML and
crow's-foot ends, so they restyle in draw.io like any other.
"""

from __future__ import annotations

from html import escape

from ..exports.drawio import FONTS, drawio_edge, drawio_file, drawio_title, drawio_vertex
from . import common as c
from .classes import _ENDS, _PAD, ClassDocument, _compartment_height, _head_height, class_layout
from .erd import _HEAD_H, _ROW_H, ERDocument, _columns_width, er_layout

__all__ = ["write_class_drawio", "write_er_drawio"]

_MONO = "Geist Mono, Consolas, monospace"
_TEXT = (
    "text;html=1;strokeColor=none;fillColor=none;align=left;verticalAlign=middle;"
    "spacingLeft=0;spacingTop=0;resizable=0;"
)
_LANE = (
    f"swimlane;html=1;whiteSpace=wrap;collapsible=0;container=1;rounded=1;arcSize=4;"
    f"absoluteArcSize=1;fontFamily={FONTS};fontColor={c.INK};strokeColor={c.BORDER};"
)
_WIRE = (
    f"html=1;rounded=0;edgeStyle=none;strokeColor={c.LINE};strokeWidth=1.5;fontFamily={FONTS};"
    f"fontSize=11;fontColor={c.MUTED};labelBackgroundColor={c.PAPER};"
)
#: draw.io's end for each end the picture draws.
_DRAWIO_END = {
    "arrow": "open;{side}Fill=0;{side}Size=10",
    "triangle": "block;{side}Fill=0;{side}Size=14",
    "diamond": "diamondThin;{side}Fill=1;{side}Size=16",
    "diamond-hollow": "diamondThin;{side}Fill=0;{side}Size=16",
    "one": "ERmandOne;{side}Fill=0;{side}Size=12",
    "zero-or-one": "ERzeroToOne;{side}Fill=0;{side}Size=12",
    "one-or-more": "ERoneToMany;{side}Fill=0;{side}Size=12",
    "zero-or-more": "ERzeroToMany;{side}Fill=0;{side}Size=12",
}


def _end(side: str, kind: str | None) -> str:
    if kind is None:
        return f"{side}Arrow=none;"
    return f"{side}Arrow=" + _DRAWIO_END[kind].format(side=side) + ";"


def _dash(pattern: str) -> str:
    return f"dashed=1;dashPattern={pattern};" if pattern else ""


def _place(
    boxes: dict[str, c.Box], links: list[c.Link], title: str, description: str, title_block: bool
) -> tuple[list[str], float, float]:
    """Places the boxes under the title as the picture does: the cells the
    title takes, the drawing's width and its height."""
    probe = list(boxes.values())
    width, _ = c.layered(probe, links, 0)
    cells: list[str] = []
    top = float(c.MARGIN)
    if title_block:
        cells, taken = drawio_title(
            title, description, c.MARGIN, c.MARGIN, max(width - 2 * c.MARGIN, 320)
        )
        top += taken
    width, bottom = c.layered(probe, links, top)
    return cells, width, bottom + c.MARGIN


def _ends(box: c.Box, cell: str) -> tuple[str, float, float, float, float]:
    return cell, box.x, box.y, box.w, box.h


def write_class_drawio(doc: ClassDocument, *, title_block: bool = True) -> str:
    """The class diagram as an uncompressed ``.drawio`` file."""
    boxes, links = class_layout(doc)
    cells, width, height = _place(boxes, links, doc.title, doc.description, title_block)
    ids = {k.id: f"class-{n}" for n, k in enumerate(doc.classes, start=1)}
    for k in doc.classes:
        b, own = boxes[k.id], ids[k.id]
        head = [f'<font style="font-size:10px" color="{c.MUTED}">«{escape(k.stereotype)}»</font>']
        head = head if k.stereotype else []
        name = f"<b>{escape(k.name)}</b>"
        head.append(f"<i>{name}</i>" if k.stereotype == "interface" else name)
        if k.quadrant:
            head.append(
                f'<font style="font-size:9px" color="{c.QUIET}"><b>{escape(k.quadrant)}</b></font>'
            )
        cells.append(
            drawio_vertex(
                own,
                "<br>".join(head),
                _LANE + f"fontSize=13;startSize={_head_height(k):g};fillColor={c.CARD};"
                f"swimlaneFillColor={c.CARD};",
                b.x,
                b.y,
                b.w,
                b.h,
            )
        )
        y = _head_height(k)
        for part, rows in (("attributes", k.attributes), ("methods", k.methods)):
            if part == "methods":  # the swimlane's header draws the first rule
                cells.append(
                    drawio_vertex(
                        f"{own}-rule",
                        "",
                        f"line;strokeWidth=1;strokeColor={c.BORDER};fillColor=none;",
                        0,
                        y - 4,
                        b.w,
                        8,
                        parent=own,
                    )
                )
            top = y + _PAD - 2
            for index, row in enumerate(rows):
                cells.append(
                    drawio_vertex(
                        f"{own}-{part}-{index + 1}",
                        escape(row),
                        _TEXT + f"fontFamily={_MONO};fontSize=11;fontColor={c.INK};",
                        _PAD,
                        top + 16 * index,
                        b.w - 2 * _PAD,
                        16,
                        parent=own,
                    )
                )
            y += _compartment_height(rows)
    for number, r in enumerate(doc.relations, start=1):
        a, b = boxes[r.source], boxes[r.target]
        dash, target_end, source_end = _ENDS[r.kind]
        cells.append(
            drawio_edge(
                f"relation-{number}",
                escape(r.label),
                _WIRE + _dash(dash) + _end("end", target_end) + _end("start", source_end),
                c.route(a, b, boxes.values()),
                source=_ends(a, ids[r.source]),
                target=_ends(b, ids[r.target]),
            )
        )
    return drawio_file(doc.slug, doc.title, cells, width, height)


def write_er_drawio(doc: ERDocument, *, title_block: bool = True) -> str:
    """The schema as an uncompressed ``.drawio`` file."""
    boxes, links = er_layout(doc)
    cells, width, height = _place(boxes, links, doc.title, doc.description, title_block)
    ids = {e.name: f"entity-{n}" for n, e in enumerate(doc.entities, start=1)}
    for e in doc.entities:
        b, own = boxes[e.name], ids[e.name]
        types, _, _ = _columns_width(e)
        cells.append(
            drawio_vertex(
                own,
                f"<b>{escape(e.name)}</b>",
                _LANE + f"fontSize=13;startSize={_HEAD_H:g};fillColor={c.CARD};"
                f"swimlaneFillColor={c.PAPER};",
                b.x,
                b.y,
                b.w,
                b.h,
            )
        )
        for index, col in enumerate(e.columns):
            y = _HEAD_H + index * _ROW_H
            if index:
                cells.append(
                    drawio_vertex(
                        f"{own}-rule-{index}",
                        "",
                        "line;strokeWidth=1;strokeColor=#e3e6ea;fillColor=none;",
                        1,
                        y - 4,
                        b.w - 2,
                        8,
                        parent=own,
                    )
                )
            row = f"{own}-column-{index + 1}"
            name = f"<b>{escape(col.name)}</b>" if "PK" in col.key else escape(col.name)
            cells += [
                drawio_vertex(
                    f"{row}-type",
                    escape(col.type),
                    _TEXT + f"fontFamily={_MONO};fontSize=11;fontColor={c.MUTED};",
                    _PAD,
                    y,
                    types + 4,
                    _ROW_H,
                    parent=own,
                ),
                drawio_vertex(
                    f"{row}-name",
                    name,
                    _TEXT + f"fontFamily={FONTS};fontSize=11.5;fontColor={c.INK};",
                    2 * _PAD + types,
                    y,
                    max(b.w - 3 * _PAD - types, 20),
                    _ROW_H,
                    parent=own,
                    tooltip=col.comment,  # draw.io shows a column's comment on hover
                ),
            ]
            if col.key:
                cells.append(
                    drawio_vertex(
                        f"{row}-key",
                        f"<b>{escape(col.key)}</b>",
                        _TEXT + f"align=right;fontFamily={FONTS};fontSize=10;fontColor={c.QUIET};",
                        b.w - _PAD - 60,
                        y,
                        60,
                        _ROW_H,
                        parent=own,
                    )
                )
    for number, r in enumerate(doc.relationships, start=1):
        a, b = boxes[r.left], boxes[r.right]
        cells.append(
            drawio_edge(
                f"relationship-{number}",
                escape(r.label),
                _WIRE
                + _dash("6 4" if r.weak else "")
                + _end("start", r.left_end)
                + _end("end", r.right_end),
                c.route(a, b, boxes.values()),
                source=_ends(a, ids[r.left]),
                target=_ends(b, ids[r.right]),
            )
        )
    return drawio_file(doc.slug, doc.title, cells, width, height)
