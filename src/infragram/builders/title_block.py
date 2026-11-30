"""The title and description an exported picture carries above its drawing.

A picture sent on its own -- pasted into a document, a chat, a slide -- used
to arrive without its name: the title and the one-line description lived only
on the HTML page. Every SVG and PNG now carries them above the drawing, the
way a reference architecture picture does: the title in the theme's ink at a
heading size, the description under it in the secondary text colour, both
left-aligned with the drawing's left edge and wrapped to its width
(``Presentation.title_block`` turns it off).

Both renderers draw it -- this module for the static picture, the editor
runtime's ``titleBlockLayout`` for every export a page makes -- from the
numbers in ``render-metrics.json`` (``title_block``), by the same rules: the
same scale, the same word wrap, the same line limits and the same place, so
the two pictures carry the same block.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from html import escape

from . import metrics

__all__ = ["TitleBlock", "lay_out", "markup", "scale", "wrap"]

#: What the last line kept ends with when the text ran on past the limit.
ELLIPSIS = "…"


def scale(width: float) -> float:
    """How much every number grows on a drawing ``width`` wide: width over
    ``scale_width``, floored to a hundredth, between 1 and ``max_scale``."""
    spec = metrics.title_block()
    grown = math.floor(width / spec.scale_width * 100) / 100
    return min(spec.max_scale, max(1.0, grown))


def wrap(text: str, capacity: int, limit: int) -> list[str]:
    """``text`` in lines of at most ``capacity`` characters, broken between
    words (a word longer than a line is split), at most ``limit`` lines; the
    last line kept ends with an ellipsis when more followed. The editor's
    ``wrapTitleLines`` is this, character for character."""
    lines: list[str] = []
    line = ""
    for word in text.split():
        while len(word) > capacity:
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:capacity])
            word = word[capacity:]
        if not word:
            continue
        if line and len(line) + 1 + len(word) > capacity:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    if line:
        lines.append(line)
    if limit <= 0:
        return []
    if len(lines) > limit:
        lines = lines[:limit]
        last = lines[-1]
        lines[-1] = (last if len(last) < capacity else last[: capacity - 1].rstrip()) + ELLIPSIS
    return lines


@dataclass(frozen=True)
class TitleBlock:
    """One laid-out block: where it stands and what each line says."""

    x: int
    top: int
    title: tuple[str, ...]
    description: tuple[str, ...]
    title_size: int
    title_weight: int
    title_line: int
    title_advance: float
    desc_size: int
    desc_line: int
    desc_advance: float
    desc_gap: int
    gap: int

    @property
    def height(self) -> int:
        return block_height(
            len(self.title), len(self.description), self.title_line, self.desc_gap, self.desc_line
        )

    @property
    def bottom(self) -> int:
        return self.top + self.height

    @property
    def width(self) -> float:
        """How wide the longest line is estimated to draw (the advance the
        checker measures text with)."""
        widths = [len(line) * self.title_size * self.title_advance for line in self.title]
        widths += [len(line) * self.desc_size * self.desc_advance for line in self.description]
        return max(widths, default=0.0)

    def title_baseline(self, index: int) -> int:
        return self.top + index * self.title_line + self.title_size

    def desc_baseline(self, index: int) -> int:
        return (
            self.top
            + len(self.title) * self.title_line
            + self.desc_gap
            + index * self.desc_line
            + self.desc_size
        )


def block_height(titles: int, descriptions: int, title_line: int, gap: int, line: int) -> int:
    return titles * title_line + (gap + descriptions * line if descriptions else 0)


def _words(text: str) -> str:
    return " ".join(str(text or "").split())


def lay_out(
    title: str,
    description: str,
    *,
    left: float,
    top: float,
    width: float,
    room: float | None = None,
) -> TitleBlock | None:
    """The block above a drawing whose left edge is ``left``, top ``top``
    and width ``width``; None when there is nothing to say or no room to
    say it.

    ``room`` is how far the drawing's top stands below the top of a canvas
    of fixed size (a size preset): the block keeps ``edge`` clear of that
    top and drops the description's lines, then the title's, that would not
    fit, so the preset's promise holds. None, on a canvas sized to its
    content, keeps every line up to the limits and lets the canvas grow.
    """
    spec = metrics.title_block()
    title, description = _words(title), _words(description)
    # A diagram written without a description repeats its title there
    # (author/diagram.py); the picture says it once. lower(), as the
    # runtime's toLowerCase: casefold() also matches ß with ss, and the two
    # pictures would differ.
    if description.lower() == title.lower():
        description = ""
    if not title and not description:
        return None
    grown = scale(width)

    def sized(value: float) -> int:
        return math.floor(value * grown)

    title_size, title_line = sized(spec.title_size), sized(spec.title_line)
    desc_size, desc_line = sized(spec.desc_size), sized(spec.desc_line)
    desc_gap, gap = sized(spec.desc_gap), sized(spec.gap)
    room_width = max(width, spec.min_width)
    title_capacity = max(8, math.floor(room_width / (title_size * spec.title_advance)))
    desc_capacity = max(8, math.floor(room_width / (desc_size * spec.desc_advance)))
    title_limit, desc_limit = spec.title_lines, spec.desc_lines
    titles = wrap(title, title_capacity, title_limit) if title else []
    descriptions = wrap(description, desc_capacity, desc_limit) if description else []
    if room is not None:
        free = room - spec.edge - gap
        title_limit = min(len(titles), max(0, math.floor(free / title_line)))
        if title and title_limit == 0:
            return None
        left_over = free - title_limit * title_line
        desc_limit = (
            0
            if left_over < desc_gap + desc_line
            else min(len(descriptions), math.floor((left_over - desc_gap) / desc_line))
        )
        if title_limit < len(titles):
            titles = wrap(title, title_capacity, title_limit)
        if desc_limit < len(descriptions):
            descriptions = wrap(description, desc_capacity, desc_limit)
        if not titles and not descriptions:
            return None
    height = block_height(len(titles), len(descriptions), title_line, desc_gap, desc_line)
    return TitleBlock(
        x=math.floor(left),
        top=math.floor(top - gap - height),
        title=tuple(titles),
        description=tuple(descriptions),
        title_size=title_size,
        title_weight=spec.title_weight,
        title_line=title_line,
        title_advance=spec.title_advance,
        desc_size=desc_size,
        desc_line=desc_line,
        desc_advance=spec.desc_advance,
        desc_gap=desc_gap,
        gap=gap,
    )


def markup(block: TitleBlock, ink: str, secondary: str, family: str) -> list[str]:
    """The block as SVG: one ``<g data-title-block>`` of text lines, the
    title in ``ink`` and the description in ``secondary``."""
    # The room the lines are counted to take, drawn as nothing: a crop that
    # measures what is drawn keeps the whole estimate, so the checker, which
    # measures text the same way, never finds a line cut off.
    out = [
        '        <g data-title-block="">',
        f'          <rect data-title-extent="" x="{block.x}" y="{block.top}" '
        f'width="{math.ceil(block.width)}" height="{block.height}" fill="none"/>',
    ]
    out += [
        f'          <text data-title-line="" x="{block.x}" y="{block.title_baseline(index)}" '
        f'fill="{ink}" font-size="{block.title_size}" font-weight="{block.title_weight}" '
        f'font-family="{family}">{escape(line, quote=False)}</text>'
        for index, line in enumerate(block.title)
    ]
    out += [
        f'          <text data-description-line="" x="{block.x}" y="{block.desc_baseline(index)}" '
        f'fill="{secondary}" font-size="{block.desc_size}" font-family="{family}">'
        f"{escape(line, quote=False)}</text>"
        for index, line in enumerate(block.description)
    ]
    out.append("        </g>")
    return out
