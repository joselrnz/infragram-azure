"""A finished picture placed on a canvas of a named size.

A picture is cropped to what it draws: its viewBox is the drawing plus a
margin, whatever the drawing's proportions. ``--size slide-16x9`` asks for
the picture a slide holds instead -- 1280 by 720, the drawing centred and
scaled to fill the slide up to the preset's own margin, the ground carried
out to the edges. The picture's crop margin is taken off first (``inset``),
so the preset's margin is the only white round the drawing: a slide used to
show the crop's margin and the preset's on top of it. Nothing is laid out
again: the drawing is the one the editor (or the static renderer) drew,
seen through a different window, so every size shows the same picture.
``fit``, the default, leaves the crop as it is.

A big diagram on a small canvas comes out with text too small to read.
:func:`framed_text_px` says how tall its smallest text is at the preset's
size, and the export warns below :data:`MIN_TEXT_PX`, pointing at ``--view``,
which draws one part of the diagram on its own.

The sizes are the document's presets (:data:`~infragram.exports.presets.SIZE_PRESETS`),
so a size a document names and a size the command line names mean the same
canvas.
"""

from __future__ import annotations

import re

from .errors import ExportError
from .presets import SIZE_PRESETS

__all__ = ["MIN_TEXT_PX", "SIZES", "frame_size", "frame_svg", "framed_text_px", "smallest_text"]

#: The sizes a picture can be framed at, ``fit`` (as drawn) first.
SIZES: tuple[str, ...] = ("fit", *(name for name in SIZE_PRESETS if name != "fit"))

_OPEN_SVG = re.compile(r"<svg\b([^>]*)>", re.IGNORECASE)
_VIEWBOX = re.compile(r'\bviewBox\s*=\s*"([^"]+)"')
_GROUND = re.compile(r"<rect\b[^>]*\bdata-export-background=\"\"[^>]*/>")
#: A font size in pixels (or unitless, which SVG reads as pixels); one in
#: em, rem or a percentage is relative and not counted.
_FONT_SIZE = re.compile(r'font-size(?:\s*=\s*"|\s*:\s*)([\d.]+)(?:px)?(?![\w%.])')
#: An icon's artwork and the picture's style sheet: text in them is not the
#: picture's own (an icon may carry a 3 px word of its own artwork).
_NOT_TEXT = re.compile(r"<(symbol|style)\b.*?</\1\s*>", re.IGNORECASE | re.DOTALL)

#: Text shorter than this, in pixels at the preset's own size, is too small
#: to read on a slide or a page: the export says so (exports/project.py).
MIN_TEXT_PX = 9.0


def frame_size(size: str) -> tuple[int, int, int] | None:
    """The canvas ``size`` names, as (width, height, margin); None for ``fit``."""
    if size not in SIZE_PRESETS:
        raise ExportError(f"unknown size {size!r}; use {', '.join(SIZES)}")
    preset = SIZE_PRESETS[size]
    if preset.width is None or preset.height is None:
        return None
    return preset.width, preset.height, preset.margin


def _number(value: float) -> str:
    """A coordinate as short as it is exact to a hundredth."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _window(
    svg: str, size: str, inset: float
) -> tuple[re.Match[str], tuple[float, ...], float] | None:
    """Where ``svg`` is seen from on the canvas ``size`` names: its opening
    tag, the window (left, top, width, height) in drawing units, and the
    drawing's scale on the canvas. None for ``fit``."""
    canvas = frame_size(size)
    if canvas is None:
        return None
    width, height, margin = canvas
    opening = _OPEN_SVG.search(svg)
    box = _VIEWBOX.search(opening.group(1)) if opening else None
    numbers = box.group(1).replace(",", " ").split() if box else []
    if opening is None or len(numbers) != 4:
        raise ExportError("a picture framed to a size needs an <svg> with a viewBox")
    x, y, w, h = (float(number) for number in numbers)
    if w <= 0 or h <= 0:
        raise ExportError(f"the picture's viewBox is empty ({box.group(1) if box else ''})")
    # the crop's own margin comes off, never more than leaves a drawing
    inset = max(0.0, min(float(inset), (w - 1) / 2, (h - 1) / 2))
    x, y, w, h = x + inset, y + inset, w - 2 * inset, h - 2 * inset
    # the drawing fills the canvas up to the preset's margin, keeping its
    # proportions; the window it is seen through is the canvas in drawing
    # units, centred on the drawing
    scale = min((width - 2 * margin) / w, (height - 2 * margin) / h)
    window_w, window_h = width / scale, height / scale
    left, top = x - (window_w - w) / 2, y - (window_h - h) / 2
    return opening, (left, top, window_w, window_h), scale


def frame_svg(svg: str, size: str, *, inset: float = 0) -> str:
    """``svg`` on the canvas ``size`` names: its width and height the preset's,
    its viewBox the drawing -- less ``inset``, the margin its crop left round
    it -- centred and filling the canvas up to the preset's margin, and the
    ground rectangle, when the picture has one, stretched to the new edges.
    ``fit`` returns ``svg`` unchanged."""
    found = _window(svg, size, inset)
    if found is None:
        return svg
    opening, (left, top, window_w, window_h), _ = found
    width, height, _ = frame_size(size) or (0, 0, 0)
    viewbox = " ".join(_number(value) for value in (left, top, window_w, window_h))

    attributes = opening.group(1)
    attributes = _VIEWBOX.sub(f'viewBox="{viewbox}"', attributes, count=1)
    for name, value in (("width", width), ("height", height)):
        pattern = re.compile(rf'(\s){name}\s*=\s*"[^"]*"')
        if pattern.search(attributes):
            attributes = pattern.sub(rf'\g<1>{name}="{value}"', attributes, count=1)
        else:
            attributes += f' {name}="{value}"'
    svg = svg[: opening.start()] + f"<svg{attributes}>" + svg[opening.end() :]

    def stretched(match: re.Match[str]) -> str:
        rect = match.group(0)
        for name, value in (("x", left), ("y", top), ("width", window_w), ("height", window_h)):
            rect = re.sub(rf'(\s){name}="[^"]*"', rf'\g<1>{name}="{_number(value)}"', rect, count=1)
        return rect

    return _GROUND.sub(stretched, svg, count=1)


def smallest_text(svg: str) -> float | None:
    """The smallest font size the picture's own text is set in, in its own
    units; None without text. Icon artwork (``<symbol>``) and the style sheet
    are left out, and so is a size in relative units."""
    drawn = _NOT_TEXT.sub("", svg)
    sizes = [float(value) for value in _FONT_SIZE.findall(drawn) if float(value) > 0]
    return min(sizes) if sizes else None


def framed_text_px(svg: str, size: str, *, inset: float = 0) -> float | None:
    """How tall the smallest text of ``svg`` comes out, in pixels, on the
    canvas ``size`` names at its own size (a PNG's scale multiplies it).
    None for ``fit``, which draws text at its own size, and for no text."""
    found = _window(svg, size, inset)
    smallest = smallest_text(svg)
    if found is None or smallest is None:
        return None
    return smallest * found[2]
