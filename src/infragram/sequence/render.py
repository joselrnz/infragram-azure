"""Drawing a sequence diagram as a standalone SVG.

Participants stand in a row, each a box (a stadium for a person, a double
border for a system outside the one drawn, a base line for a data store)
with its name, detail and quadrant tag; a dashed lifeline drops from each.
Messages run down the page in time order: a call is a solid line with a
filled head, an asynchronous message a solid line with an open head, a reply
a dashed line with an open head, a self-call a loop on the right of its
lifeline. A numbered message carries its step in a dark circle, as an
architecture picture's steps do. Fragments are outlined frames with their
operator in a corner tab and each guard in brackets; a branch after the
first starts under a dashed divider. Notes are folded-corner boxes. A small
legend under the drawing says what each line means.

The page is laid out once, in :func:`layout`: columns far enough apart for
every label between them, rows tall enough for what they hold.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from html import escape

from .model import Fragment, Message, Note, Participant, SequenceDocument

__all__ = ["render_sequence_svg"]

# The house look: the same faces, inks and sizes an architecture picture uses.
FONT = "'Inter', sans-serif"
INK = "#16191f"
MUTED = "#4a5568"
QUIET = "#5b6472"
LINE = "#5b6b82"
BORDER = "#9aa3ae"
PAPER = "#ffffff"
CARD = "#f7f8fa"
STEP = "#232f3e"

MARGIN = 40
TITLE_SIZE, DESC_SIZE = 20, 13
HEAD_H = 56
#: The artwork above a participant's name, and how much taller it makes the
#: row of heads when any participant has one.
ICON = 28
ICON_ROOM = ICON + 8
HEAD_MIN_W = 132
HEAD_PAD = 14
COLUMN_GAP = 48
ROW = 40
SELF_ROW = 52
LABEL_SIZE = 12
ADVANCE = 0.58  # width of a character in em, the face's average
NOTE_LINE = 16
FRAGMENT_TOP = 30
FRAGMENT_BOTTOM = 12
FRAGMENT_PAD = 22
NEST = 10
STEP_R = 9
#: A halo in the paper's colour under a label, so a lifeline or a frame's
#: border passing behind it never runs through the words.
HALO = f'stroke="{PAPER}" stroke-width="4" stroke-linejoin="round" paint-order="stroke"'


def _width(text: str, size: float = LABEL_SIZE) -> float:
    return len(text) * size * ADVANCE


@dataclass
class _Row:
    """One thing drawn at a height: a message, a note, a fragment's edge."""

    y: float
    what: str  # message, note, open, divider, close
    event: Message | Note | Fragment | None = None
    guard: str = ""
    depth: int = 0
    lines: list[str] = field(default_factory=list)


@dataclass
class _Box:
    """A fragment's frame, as laid out."""

    fragment: Fragment
    top: float
    bottom: float = 0.0
    dividers: list[tuple[float, str]] = field(default_factory=list)
    depth: int = 0
    left: float = 0.0
    right: float = 0.0


def _label(event: Message) -> str:
    return f"{event.text}" if event.text else ""


def _columns(doc: SequenceDocument) -> dict[str, float]:
    """Each lifeline's x: far enough apart for every head and every label
    between two lifelines, the first a margin in."""
    order = [p.id for p in doc.participants]
    index = {pid: i for i, pid in enumerate(order)}
    heads = {p.id: _head_width(p) for p in doc.participants}
    need: dict[tuple[int, int], float] = {}
    for message in doc.messages():
        a, b = index[message.source], index[message.target]
        lead = 2 * STEP_R + 6 if message.step else 0
        span = _width(_label(message)) + lead + 28
        if a == b:
            # a self-call's label sits right of its loop, before the next lifeline
            key = (a, min(a + 1, len(order) - 1))
            if key[0] != key[1]:
                need[key] = max(need.get(key, 0), span + 40)
            continue
        key = (min(a, b), max(a, b))
        need[key] = max(need.get(key, 0), span)
    xs: list[float] = []
    for k, pid in enumerate(order):
        if k == 0:
            xs.append(MARGIN + heads[pid] / 2)
            continue
        x = xs[k - 1] + (heads[order[k - 1]] + heads[pid]) / 2 + COLUMN_GAP
        for (i, j), span in need.items():
            if j == k:
                x = max(x, xs[i] + span)
        xs.append(x)
    return {pid: xs[i] for i, pid in enumerate(order)}


def _head_width(p: Participant) -> float:
    words = max(_width(p.name, 13) * 1.05, _width(p.detail, 11), _width(p.quadrant, 9))
    return max(HEAD_MIN_W, math.ceil(words + 2 * HEAD_PAD + (24 if p.kind == "actor" else 0)))


def _rows(events: list, y: float, depth: int, out: list[_Row], boxes: list[_Box]) -> float:
    """Lays ``events`` out from height ``y``; returns the height after them."""
    for event in events:
        if isinstance(event, Message):
            y += SELF_ROW if event.source == event.target else ROW
            out.append(_Row(y=y, what="message", event=event, depth=depth))
        elif isinstance(event, Note):
            lines = event.text.split("\n")
            y += 14
            out.append(_Row(y=y, what="note", event=event, depth=depth, lines=lines))
            y += len(lines) * NOTE_LINE + 10
        else:
            y += 18
            box = _Box(fragment=event, top=y, depth=depth)
            boxes.append(box)
            for index, branch in enumerate(event.branches):
                if index:
                    y += 10
                    box.dividers.append((y, branch.guard))
                y += FRAGMENT_TOP - (6 if index else 0)
                y = _rows(branch.events, y, depth + 1, out, boxes)
            y += FRAGMENT_BOTTOM
            box.bottom = y
    return y


def _fragment_span(fragment: Fragment, xs: dict[str, float]) -> tuple[float, float]:
    """The lifelines a fragment's messages and notes touch, as x bounds."""
    touched: list[float] = []

    def walk(events: list) -> None:
        for event in events:
            if isinstance(event, Message):
                touched.extend((xs[event.source], xs[event.target]))
                if event.source == event.target:
                    touched.append(xs[event.source] + 40 + _width(_label(event)))
            elif isinstance(event, Note):
                spots = [xs[pid] for pid in event.over]
                width = _note_width(event.text.split("\n"))
                if len(spots) == 1:
                    touched.extend((spots[0] - width / 2, spots[0] + width / 2))
                else:
                    touched.extend((min(spots) - 20, max(min(spots) - 20 + width, max(spots) + 20)))
            else:
                for branch in event.branches:
                    walk(branch.events)

    for branch in fragment.branches:
        walk(branch.events)
    if not touched:
        first = min(xs.values())
        return first, first
    return min(touched), max(touched)


def _ground(x: float, baseline: float, text: str, size: float, anchor: str = "start") -> str:
    """A paper-coloured box behind a label, so a dashed lifeline or a frame's
    border passing behind it stops at the words instead of running between
    the letters."""
    width = _width(text, size) + 6
    left = x - 3 if anchor == "start" else x - width / 2 if anchor == "middle" else x - width + 3
    return (
        f'<rect data-ground="" x="{left:g}" y="{baseline - size:g}" width="{width:g}" '
        f'height="{size + 4:g}" fill="{PAPER}"/>'
    )


def _note_width(lines: list[str]) -> float:
    return max(max(_width(line, 11.5) for line in lines) + 24, 120)


def _artwork(qualified: str) -> str | None:
    """A catalog icon's SVG markup by ``collection:icon``, or None."""
    from ..builders.architecture import icon_for
    from ..models.topology import TopologyElement

    collection, _, slug = qualified.partition(":")
    element = TopologyElement(
        id="icon", name=slug, type="resource", attributes={"collection": collection, "icon": slug}
    )
    try:
        found = icon_for(element, explicit_only=True)
    except (KeyError, ValueError, OSError):
        return None
    if found is None:
        return None
    return found.markup if found.markup is not None else found.path.read_text(encoding="utf-8")


def icon_data_uri(markup: str) -> str:
    """An icon's SVG as a data URI an image can load."""
    import base64

    # an SVG loaded as an image needs its namespace; the gallery's glyphs
    # leave it to the page they are pasted into
    if "xmlns=" not in markup[: markup.find(">") + 1]:
        markup = markup.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    return "data:image/svg+xml;base64," + base64.b64encode(markup.encode("utf-8")).decode("ascii")


def _icon_image(markup: str, x: float, y: float) -> str:
    return (
        f'<image data-icon="" href="{icon_data_uri(markup)}" x="{x - ICON / 2:g}" '
        f'y="{y:g}" width="{ICON}" height="{ICON}" preserveAspectRatio="xMidYMid meet"/>'
    )


def _head(p: Participant, x: float, y: float, h: float = HEAD_H) -> list[str]:
    w = _head_width(p)
    left = x - w / 2
    out = []
    if p.kind == "actor":
        out.append(
            f'<rect x="{left:g}" y="{y:g}" width="{w:g}" height="{h}" rx="{h / 2:g}" '
            f'fill="{CARD}" stroke="{BORDER}" stroke-width="1"/>'
        )
    else:
        out.append(
            f'<rect x="{left:g}" y="{y:g}" width="{w:g}" height="{h}" rx="6" fill="{CARD}" '
            f'stroke="{BORDER}" stroke-width="1"/>'
        )
        if p.kind == "external":
            out.append(
                f'<rect x="{left + 3:g}" y="{y + 3:g}" width="{w - 6:g}" height="{h - 6}" rx="3" '
                f'fill="none" stroke="{BORDER}" stroke-width="1"/>'
            )
    lines = [(p.name, 13, 600, INK)]
    if p.detail:
        lines.append((p.detail, 11, 400, MUTED))
    if p.quadrant:
        lines.append((p.quadrant, 9, 600, QUIET))
    total = sum(size + 4 for _, size, _, _ in lines) - 4
    markup = _artwork(p.icon) if p.icon else None
    if markup is not None:
        out.append(_icon_image(markup, x, y + 8))
    # a row of heads with artwork: every name starts at one height under the
    # icon's room, so the names line up across the row; else centred
    baseline = y + ICON_ROOM + 4 if h > HEAD_H else y + (h - total) / 2
    for text, size, weight, ink in lines:
        baseline += size
        out.append(
            f'<text x="{x:g}" y="{baseline:g}" fill="{ink}" font-size="{size}" '
            f'font-weight="{weight}" font-family="{FONT}" text-anchor="middle">{escape(text)}</text>'
        )
        baseline += 4
    return [f'<g data-participant="{escape(p.id, quote=True)}">', *out, "</g>"]


def _arrowhead(x: float, y: float, direction: int, filled: bool) -> str:
    """A head at (x, y) pointing right (1) or left (-1)."""
    back = x - 9 * direction
    if filled:
        return (
            f'<path d="M{x:g},{y:g} L{back:g},{y - 4.5:g} L{back:g},{y + 4.5:g} Z" '
            f'fill="{LINE}" stroke="none"/>'
        )
    return (
        f'<path d="M{back:g},{y - 4.5:g} L{x:g},{y:g} L{back:g},{y + 4.5:g}" fill="none" '
        f'stroke="{LINE}" stroke-width="1.5" stroke-linejoin="round"/>'
    )


def _step(x: float, y: float, number: int) -> str:
    return (
        f'<circle cx="{x:g}" cy="{y:g}" r="{STEP_R}" fill="{STEP}"/>'
        f'<text x="{x:g}" y="{y + 3.8:g}" fill="#ffffff" font-size="10.5" font-weight="700" '
        f'font-family="{FONT}" text-anchor="middle">{number}</text>'
    )


def _message(row: _Row, xs: dict[str, float]) -> list[str]:
    m = row.event
    assert isinstance(m, Message)
    x1, x2, y = xs[m.source], xs[m.target], row.y
    dash = ' stroke-dasharray="6 4"' if m.kind == "reply" else ""
    filled = m.kind == "call"
    label = _label(m)
    out = [f'<g data-message="{m.kind}">']
    if m.source == m.target:
        top = y - 22
        out.append(
            f'<path d="M{x1:g},{top:g} H{x1 + 34:g} V{y:g} H{x1 + 6:g}" fill="none" '
            f'stroke="{LINE}" stroke-width="1.5"{dash}/>'
        )
        out.append(_arrowhead(x1 + 1, y, -1, filled))
        text_x, anchor, text_y = x1 + 42, "start", top + 10
    else:
        direction = 1 if x2 > x1 else -1
        end = x2 - direction * 1
        out.append(
            f'<line x1="{x1:g}" y1="{y:g}" x2="{end - direction * 8:g}" y2="{y:g}" '
            f'stroke="{LINE}" stroke-width="1.5"{dash}/>'
        )
        out.append(_arrowhead(end, y, direction, filled))
        text_x, anchor, text_y = (x1 + x2) / 2, "middle", y - 8
    if m.step:
        width = _width(label)
        lead = 2 * STEP_R + 6
        if anchor == "middle":
            start = text_x - (width + lead) / 2
            out.append(_step(start + STEP_R, text_y - 4, m.step))
            text_x, anchor = start + lead, "start"
        else:
            out.append(_step(text_x + STEP_R, text_y - 4, m.step))
            text_x += lead
    if label:
        out.append(_ground(text_x, text_y, label, LABEL_SIZE, anchor))
        out.append(
            f'<text x="{text_x:g}" y="{text_y:g}" fill="{INK}" font-size="{LABEL_SIZE}" '
            f'font-family="{FONT}" text-anchor="{anchor}" {HALO}>{escape(label)}</text>'
        )
    out.append("</g>")
    return out


def note_box(row: _Row, xs: dict[str, float]) -> tuple[float, float, float, float]:
    """A note's left, top, width and height."""
    n = row.event
    assert isinstance(n, Note)
    spots = [xs[pid] for pid in n.over]
    width = _note_width(row.lines)
    left = min(spots) - 20 if len(spots) == 2 else spots[0] - width / 2
    if len(spots) == 2:
        width = max(width, max(spots) - min(spots) + 40)
    return left, row.y - 10, width, len(row.lines) * NOTE_LINE + 10


def _note(row: _Row, xs: dict[str, float]) -> list[str]:
    n = row.event
    assert isinstance(n, Note)
    left, top, width, height = note_box(row, xs)
    fold = 8
    out = [
        f'<g data-note=""><path d="M{left:g},{top:g} H{left + width - fold:g} '
        f'L{left + width:g},{top + fold:g} V{top + height:g} H{left:g} Z" fill="#fffdf2" '
        f'stroke="{BORDER}" stroke-width="1"/>',
        f'<path d="M{left + width - fold:g},{top:g} V{top + fold:g} H{left + width:g}" '
        f'fill="none" stroke="{BORDER}" stroke-width="1"/>',
    ]
    for index, line in enumerate(row.lines):
        out.append(
            f'<text x="{left + 12:g}" y="{top + 17 + index * NOTE_LINE:g}" fill="{INK}" '
            f'font-size="11.5" font-family="{FONT}">{escape(line)}</text>'
        )
    out.append("</g>")
    return out


def _frame(box: _Box) -> list[str]:
    left, right = box.left, box.right
    kind = box.fragment.kind
    tab_w = _width(kind, 11) + 22
    out = [
        f'<g data-fragment="{kind}">',
        f'<rect x="{left:g}" y="{box.top:g}" width="{right - left:g}" '
        f'height="{box.bottom - box.top:g}" rx="4" fill="none" stroke="{BORDER}" stroke-width="1.25"/>',
        f'<path d="M{left:g},{box.top + 18:g} H{left + tab_w - 6:g} L{left + tab_w:g},'
        f'{box.top + 12:g} V{box.top:g}" fill="none" stroke="{BORDER}" stroke-width="1.25"/>',
        f'<text x="{left + 8:g}" y="{box.top + 13:g}" fill="{INK}" font-size="11" '
        f'font-weight="700" font-family="{FONT}">{escape(kind)}</text>',
    ]
    guard = box.fragment.branches[0].guard if box.fragment.branches else ""
    if guard:
        out.append(_ground(left + tab_w + 8, box.top + 13, f"[{guard}]", 11))
        out.append(
            f'<text x="{left + tab_w + 8:g}" y="{box.top + 13:g}" fill="{MUTED}" font-size="11" '
            f'font-family="{FONT}" {HALO}>[{escape(guard)}]</text>'
        )
    for y, divider_guard in box.dividers:
        out.append(
            f'<line x1="{left:g}" y1="{y:g}" x2="{right:g}" y2="{y:g}" stroke="{BORDER}" '
            f'stroke-width="1.25" stroke-dasharray="5 4"/>'
        )
        if divider_guard:
            out.append(_ground(left + 8, y + 14, f"[{divider_guard}]", 11))
            out.append(
                f'<text x="{left + 8:g}" y="{y + 14:g}" fill="{MUTED}" font-size="11" '
                f'font-family="{FONT}" {HALO}>[{escape(divider_guard)}]</text>'
            )
    out.append("</g>")
    return out


def _wrap(text: str, width: float, size: float) -> list[str]:
    words, lines = text.split(), [""]
    for word in words:
        trial = f"{lines[-1]} {word}".strip()
        if _width(trial, size) > width and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = trial
    return [line for line in lines if line]


def _legend(y: float, left: float) -> tuple[list[str], float]:
    """What each line means, in one row under the drawing."""
    out = ['<g data-legend-strip="">']
    x = left
    for text, dash, filled in (
        ("call, waits for the answer", "", True),
        ("message, not waited on", "", False),
        ("reply", "6 4", False),
    ):
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(
            f'<line x1="{x:g}" y1="{y:g}" x2="{x + 30:g}" y2="{y:g}" stroke="{LINE}" '
            f'stroke-width="1.5"{dash_attr}/>'
        )
        out.append(_arrowhead(x + 38, y, 1, filled))
        out.append(
            f'<text x="{x + 46:g}" y="{y + 4:g}" fill="{MUTED}" font-size="11" '
            f'font-family="{FONT}">{escape(text)}</text>'
        )
        x += 46 + _width(text, 11) + 32
    out.append("</g>")
    return out, x


def _base_width(doc: SequenceDocument, xs: dict[str, float]) -> float:
    """The page's width before fragments: the heads and self-calls' labels."""
    right_edge = max((xs[p.id] + _head_width(p) / 2 for p in doc.participants), default=MARGIN)
    for message in doc.messages():
        if message.source == message.target:
            right_edge = max(right_edge, xs[message.source] + 42 + _width(_label(message)) + 24)
    return right_edge + MARGIN


@dataclass
class Layout:
    """Where everything stands, from the heads' top down: what the SVG and
    the draw.io file both draw."""

    xs: dict[str, float]
    head_top: float
    head_h: float
    rows: list[_Row]
    boxes: list[_Box]
    #: where the lifelines end
    end: float
    width: float


def layout(doc: SequenceDocument, xs: dict[str, float], head_top: float, width: float) -> Layout:
    """Lays the sequence out under ``head_top`` on a page at least ``width`` wide."""
    head_h = HEAD_H + (ICON_ROOM if any(p.icon for p in doc.participants) else 0)
    rows: list[_Row] = []
    boxes: list[_Box] = []
    end = _rows(doc.events, head_top + head_h + 8, 0, rows, boxes) + 28
    # fragments: the lifelines they touch, padded, nested ones inside their parents
    for box in boxes:
        lo, hi = _fragment_span(box.fragment, xs)
        pad = FRAGMENT_PAD - box.depth * NEST
        box.left = lo - max(pad, 10) - 16
        box.right = hi + max(pad, 10) + 16
        width = max(width, box.right + MARGIN)
    return Layout(xs, head_top, head_h, rows, boxes, end, width)


def render_sequence_svg(doc: SequenceDocument, *, title_block: bool = True) -> str:
    """The sequence as a standalone SVG, its faces embedded."""
    from ..catalog.fonts import font_css_for

    problems = doc.check()
    if problems:
        raise ValueError("; ".join(problems))
    xs = _columns(doc)
    width = _base_width(doc, xs)

    parts: list[str] = []
    y = MARGIN
    if title_block:
        parts.append(
            f'<text x="{MARGIN}" y="{y + TITLE_SIZE:g}" fill="{INK}" font-size="{TITLE_SIZE}" '
            f'font-weight="600" font-family="{FONT}">{escape(doc.title)}</text>'
        )
        y += TITLE_SIZE + 10
        for line in _wrap(doc.description, max(width - 2 * MARGIN, 320), DESC_SIZE):
            y += DESC_SIZE + 5
            parts.append(
                f'<text x="{MARGIN}" y="{y:g}" fill="{MUTED}" font-size="{DESC_SIZE}" '
                f'font-family="{FONT}">{escape(line)}</text>'
            )
        y += 24
    head_top = y
    unknown = [p.icon for p in doc.participants if p.icon and _artwork(p.icon) is None]
    if unknown:
        raise ValueError(f"no catalog artwork for {', '.join(unknown)}")
    placed = layout(doc, xs, head_top, width)
    head_h, rows, boxes, end, width = (
        placed.head_h,
        placed.rows,
        placed.boxes,
        placed.end,
        placed.width,
    )

    body: list[str] = []
    for p in doc.participants:
        x = xs[p.id]
        body.append(
            f'<line data-lifeline="{escape(p.id, quote=True)}" x1="{x:g}" y1="{head_top + head_h:g}" '
            f'x2="{x:g}" y2="{end:g}" stroke="{BORDER}" stroke-width="1" stroke-dasharray="4 4"/>'
        )
    for box in boxes:
        body += _frame(box)
    for row in rows:
        body += _message(row, xs) if row.what == "message" else _note(row, xs)
    for p in doc.participants:
        body += _head(p, xs[p.id], head_top, head_h)
    legend, legend_right = _legend(end + 28, MARGIN)
    width = max(width, legend_right + MARGIN)
    height = end + 28 + 16 + MARGIN

    svg = "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" '
            f'width="{width:g}" height="{height:g}" role="img" aria-label="{escape(doc.title, quote=True)}" '
            f'data-infragram-sequence="true">',
            f"<title>{escape(doc.title)}</title>",
            f'<rect width="{width:g}" height="{height:g}" fill="{PAPER}"/>',
            *parts,
            *body,
            *legend,
            "</svg>",
        ]
    )
    css = font_css_for(svg)
    if css:
        svg = svg.replace("<title>", f'<style type="text/css">{css}</style>\n<title>', 1)
    return svg + "\n"
