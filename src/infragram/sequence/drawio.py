"""A sequence diagram as a draw.io file (``.drawio``), laid out as the
picture is.

Each participant is draw.io's UML lifeline (an actor's is the stick figure)
with its name, detail, quadrant tag and icon in the head; each message is an
arrow pinned to its two lifelines at the height the picture draws it, a call
with a filled head, an asynchronous message an open one, a reply dashed; a
self-call loops off the right of its lifeline. A numbered message leads with
its step (``1. POST /orders``). Fragments are draw.io's UML frames with the
operator in the tab and each guard in brackets, later branches under a dashed
divider; notes are draw.io notes.
"""

from __future__ import annotations

from html import escape

from ..exports.drawio import FONTS, drawio_edge, drawio_file, drawio_title, drawio_vertex
from .model import Message, SequenceDocument
from .render import (
    BORDER,
    INK,
    LINE,
    MARGIN,
    MUTED,
    PAPER,
    QUIET,
    _artwork,
    _base_width,
    _columns,
    _head_width,
    _width,
    icon_data_uri,
    layout,
    note_box,
)

__all__ = ["write_sequence_drawio"]

_WIRE = (
    f"html=1;rounded=0;edgeStyle=none;strokeColor={LINE};strokeWidth=1.5;fontFamily={FONTS};"
    f"fontSize=12;fontColor={INK};labelBackgroundColor={PAPER};verticalAlign=bottom;"
)
_HEADS = {
    "call": "endArrow=block;endFill=1;endSize=8;",
    "async": "endArrow=open;endFill=0;endSize=10;",
    "reply": "endArrow=open;endFill=0;endSize=10;dashed=1;dashPattern=6 4;",
}
_TEXT = "text;html=1;strokeColor=none;fillColor=none;align=left;verticalAlign=middle;"


def _head_label(name: str, detail: str, quadrant: str, icon: str) -> str:
    parts = []
    if icon:
        markup = _artwork(icon)
        if markup:
            parts.append(f'<img src="{icon_data_uri(markup)}" width="28" height="28">')
    parts.append(f"<b>{escape(name)}</b>")
    if detail:
        parts.append(f'<font style="font-size:11px" color="{MUTED}">{escape(detail)}</font>')
    if quadrant:
        parts.append(
            f'<font style="font-size:9px" color="{QUIET}"><b>{escape(quadrant)}</b></font>'
        )
    return "<br>".join(parts)


def write_sequence_drawio(doc: SequenceDocument, *, title_block: bool = True) -> str:
    """The sequence as an uncompressed ``.drawio`` file."""
    problems = doc.check()
    if problems:
        raise ValueError("; ".join(problems))
    unknown = [p.icon for p in doc.participants if p.icon and _artwork(p.icon) is None]
    if unknown:
        raise ValueError(f"no catalog artwork for {', '.join(unknown)}")
    xs = _columns(doc)
    width = _base_width(doc, xs)
    cells: list[str] = []
    head_top = float(MARGIN)
    if title_block:
        cells, taken = drawio_title(
            doc.title, doc.description, MARGIN, MARGIN, max(width - 2 * MARGIN, 320)
        )
        head_top += taken
    placed = layout(doc, xs, head_top, width)

    # fragments first, so lifelines and arrows draw over their frames
    for number, box in enumerate(placed.boxes, start=1):
        kind = box.fragment.kind
        tab_w = _width(kind, 11) + 22
        own = f"fragment-{number}"
        cells.append(
            drawio_vertex(
                own,
                f"<b>{escape(kind)}</b>",
                f"shape=umlFrame;html=1;whiteSpace=wrap;width={tab_w:g};height=18;"
                f"boundedLbl=1;verticalAlign=top;align=left;spacingLeft=4;spacingTop=-2;"
                f"fontFamily={FONTS};fontSize=11;fontColor={INK};strokeColor={BORDER};"
                "strokeWidth=1.25;fillColor=none;rounded=1;arcSize=2;absoluteArcSize=1;",
                box.left,
                box.top,
                box.right - box.left,
                box.bottom - box.top,
            )
        )
        guards = [(box.top, box.left + tab_w + 8, box.fragment.branches[0].guard)]
        for index, (y, guard) in enumerate(box.dividers, start=1):
            cells.append(
                drawio_edge(
                    f"{own}-divider-{index}",
                    "",
                    f"html=1;endArrow=none;startArrow=none;strokeColor={BORDER};"
                    "strokeWidth=1.25;dashed=1;dashPattern=5 4;",
                    [(box.left, y), (box.right, y)],
                )
            )
            guards.append((y + 2, box.left + 8, guard))
        for index, (y, x, guard) in enumerate(guards):
            if guard:
                cells.append(
                    drawio_vertex(
                        f"{own}-guard-{index}",
                        escape(f"[{guard}]"),
                        _TEXT + f"fontFamily={FONTS};fontSize=11;fontColor={MUTED};",
                        x,
                        y,
                        _width(f"[{guard}]", 11) + 12,
                        18,
                    )
                )

    lifelines: dict[str, tuple[str, float, float, float, float]] = {}
    for number, p in enumerate(doc.participants, start=1):
        w = _head_width(p)
        x, h = placed.xs[p.id] - w / 2, placed.end - head_top
        own = f"lifeline-{number}"
        # a person's head is a stadium, as in the picture (draw.io's stick figure
        # would stand over the label); a data store's has square corners
        corner = {"actor": "arcSize=50;", "database": "arcSize=0;"}.get(p.kind, "arcSize=6;")
        cells.append(
            drawio_vertex(
                own,
                _head_label(p.name, p.detail, p.quadrant, p.icon),
                "shape=umlLifeline;perimeter=lifelinePerimeter;html=1;whiteSpace=wrap;"
                f"container=0;collapsible=0;recursiveResize=0;outlineConnect=0;"
                f"size={placed.head_h:g};fontFamily={FONTS};fontSize=13;fontColor={INK};"
                f"fillColor=#f7f8fa;strokeColor={BORDER};dashed=0;rounded=1;{corner}"
                "absoluteArcSize=1;",
                x,
                head_top,
                w,
                h,
            )
        )
        lifelines[p.id] = (own, x, head_top, w, h)

    for number, row in enumerate(placed.rows, start=1):
        if row.what == "message":
            m = row.event
            assert isinstance(m, Message)
            x1, x2, y = placed.xs[m.source], placed.xs[m.target], row.y
            label = f"{m.step}. {m.text}" if m.step else m.text
            if m.source == m.target:
                points = [(x1, y - 22), (x1 + 34, y - 22), (x1 + 34, y), (x1, y)]
                style = _WIRE + _HEADS[m.kind] + "align=left;labelPosition=right;"
            else:
                points = [(x1, y), (x2, y)]
                style = _WIRE + _HEADS[m.kind]
            cells.append(
                drawio_edge(
                    f"message-{number}",
                    escape(label),
                    style,
                    points,
                    source=lifelines[m.source],
                    target=lifelines[m.target],
                )
            )
        else:
            left, top, w, h = note_box(row, placed.xs)
            cells.append(
                drawio_vertex(
                    f"note-{number}",
                    "<br>".join(escape(line) for line in row.lines),
                    f"shape=note;size=8;html=1;whiteSpace=wrap;align=left;verticalAlign=top;"
                    f"spacingLeft=8;spacingTop=2;fontFamily={FONTS};fontSize=11.5;fontColor={INK};"
                    f"fillColor=#fffdf2;strokeColor={BORDER};",
                    left,
                    top,
                    w,
                    h,
                )
            )
    return drawio_file(doc.slug, doc.title, cells, placed.width, placed.end + MARGIN)
