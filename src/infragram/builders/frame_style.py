"""One description of how a frame draws, for every renderer.

A frame is drawn by the Python renderer (builders/render.py), by the editor
runtime from the state the shell writes into the page, and as the sidebar's
gallery thumbnail. All three read colour, dash, weight, tab and caption from
this module, never from the theme on their own, so one frame cannot draw
three ways. A caller adds only what is specific to it -- a ``<symbol>`` id or
a data URI for the badge.

The numbers both renderers share -- tab size, glyph inset, caption gap and
baseline -- live in ``assets/catalog/render-metrics.json`` under ``frame``;
the generic glyph for each frame kind lives in
``assets/catalog/frame-glyphs.json``. ``tests/unit/test_frame_parity.py``
renders every frame both ways and compares.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from html import escape

from pydantic import BaseModel, ConfigDict, Field

from ..catalog import ink
from ..catalog.ink import on_dark
from ..paths import skill_assets
from . import metrics
from .ink import blend, legible, rgba, saturation, softened
from .scene import ClusterStyle

_FRAME = metrics.frame()
#: Kinds drawn with no tab and no glyph (render-metrics.json ``frame``).
BARE_KINDS = frozenset(_FRAME["bare_kinds"])
#: How far in from the left border a bare frame's title starts.
BARE_LABEL_X = int(_FRAME["bare_label_x"])
#: Below this saturation a frame's colour is a grey, and its title takes the
#: theme's ink: a grey title read as a disabled one.
NEUTRAL = 0.2
#: A tinted frame on a dark canvas: its hue lightened to this lightness, with
#: this share of its saturation, at this alpha. The paper tint laid on a near
#: black ground turned a teal subnet slate and a green one olive.
DARK_TINT_LIGHTNESS = 0.7
DARK_TINT_KEEP = 0.5
DARK_TINT_ALPHA = 0.14


class FramePaint(BaseModel):
    """Everything a renderer needs to draw one frame of one kind."""

    model_config = ConfigDict(frozen=True)

    stroke: str
    fill: str
    dash: str | None
    width: float
    radius: int
    tab: int
    #: What the corner tab is painted: the paper, or the frame's own colour.
    tab_fill: str
    #: The ink a mono badge or the generic glyph takes on that tab.
    glyph_ink: str
    #: True when the tab is the paper rather than the frame's own colour. A
    #: coloured tab needs a single-ink glyph to read against it; a paper tab
    #: is white, so the vendor's own full-colour badge keeps its colours.
    paper_tab: bool
    #: The theme's badge for the kind (``collection:slug``), or "" for the
    #: generic glyph.
    badge: str
    label_color: str
    label_font: str
    label_size: float
    label_weight: int | None
    label_tracking: str
    label_case: str
    pad: int
    #: No tab and no glyph: a plain grouping, whose glyph said nothing. Its
    #: title sits ``BARE_LABEL_X`` in from the border on the tab's baseline.
    bare: bool = False
    #: What a tinted frame's inside looks like as one opaque colour: its tint
    #: laid over the paper; "" for a frame with no fill. A caption on a
    #: tinted frame takes it as its halo, so the letters keep off the wire
    #: without a box of the paper round them (``captions.ground_at``).
    ground: str = ""


def frame_paint(
    cs: ClusterStyle, theme: Mapping[str, str], kind: str, *, depth: int = 0
) -> FramePaint:
    """Derive one frame's look from the theme's boundary style.

    Colour is the theme's entry for the kind, else the theme's frame colour;
    only a theme that declares neither falls back to the border role faded
    by nesting depth, the one place depth still matters. Fill is ``none``
    unless the theme declares one for the kind.
    """
    declared = cs.color_for(kind)
    if declared:
        stroke = theme.get(declared, declared)
    else:
        stroke = rgba(theme[cs.border_role], cs.border_at(depth))
    declared_fill = cs.fill_for(kind)
    paper = theme["paper"]
    dark = getattr(theme, "dark", False)
    # What the title is read against: the paper, or the paper under the tint.
    ground = paper
    if declared_fill and declared_fill != "none":
        fill_paint = theme.get(declared_fill, declared_fill)
        alpha = cs.fill_tint
        if dark:
            # A clean light tint of the hue, not the paper tint on black.
            fill_paint = softened(fill_paint, DARK_TINT_LIGHTNESS, DARK_TINT_KEEP)
            alpha = DARK_TINT_ALPHA
        fill = rgba(fill_paint, alpha)
        ground = blend(fill_paint, alpha, paper)
    else:
        fill = "none"
    # A library's own colour on a dark ground: kept while it can be seen,
    # lifted when it cannot (catalog/ink.py on_dark). Without this an AWS
    # cloud frame is navy on near-black -- a border and a title drawn where
    # nobody can read them -- in the picture and on the canvas alike.
    if dark:
        stroke = on_dark(stroke, paper)
    # The title is a heading in readable ink: the frame's own hue where it
    # has one, moved just far enough from what it sits on to hold 4.5:1 --
    # darker on paper, lighter on a dark canvas -- and the theme's ink where
    # the frame's colour is a grey.
    coloured = bool(declared) and saturation(stroke) >= NEUTRAL
    label_color = legible(stroke if coloured else theme["ink"], ground)
    paper_tab = cs.tab_fill == "paper"
    badge = cs.icon_for(kind)
    return FramePaint(
        stroke=stroke,
        fill=fill,
        dash=cs.dash_for(kind),
        width=cs.width_for(kind),
        radius=cs.radius_for(kind),
        tab=cs.tab,
        # a paper tab is the ground it sits on: the paper, or a tinted frame's
        # tint over it, so it never shows as a light patch on the tint
        tab_fill=ground if paper_tab else stroke,
        glyph_ink=stroke if paper_tab else paper,
        paper_tab=paper_tab,
        badge=badge,
        label_color=label_color,
        label_font=cs.label_font,
        label_size=cs.label_size,
        label_weight=cs.label_weight,
        label_tracking=cs.label_tracking,
        label_case=cs.label_case,
        pad=cs.pad,
        bare=kind in BARE_KINDS and not badge,
        ground=ground if fill != "none" else "",
    )


class FrameGlyphs(BaseModel):
    """``assets/catalog/frame-glyphs.json``: one stroked mark per frame kind."""

    model_config = ConfigDict(extra="forbid")

    description: str = ""
    view_box: str
    stroke_width: float
    default: str
    glyphs: dict[str, str] = Field(default_factory=dict)


@lru_cache(maxsize=1)
def _glyphs() -> FrameGlyphs:
    path = skill_assets() / "catalog" / "frame-glyphs.json"
    return FrameGlyphs.model_validate_json(path.read_text(encoding="utf-8"))


def frame_glyph_body(kind: str) -> str:
    """The generic glyph's path body for a frame kind (a plain box if none)."""
    doc = _glyphs()
    return doc.glyphs.get(kind, doc.default)


def _glyph_style(paint: str) -> str:
    doc = _glyphs()
    return (
        f'fill="none" stroke="{escape(str(paint), quote=True)}" stroke-width="{doc.stroke_width}" '
        'stroke-linecap="round" stroke-linejoin="round"'
    )


def frame_glyph_svg(kind: str, paint: str) -> str:
    """The generic glyph as a standalone ``<svg>`` (the editor's data URI)."""
    doc = _glyphs()
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{doc.view_box}" {_glyph_style(paint)}>'
        f"{frame_glyph_body(kind)}</svg>"
    )


def title_pull(artwork: bytes | None, glyph: float, *, paper_tab: bool = True) -> int:
    """How far a frame's title moves toward its tab glyph, in whole pixels:
    the air the glyph's artwork leaves on its right inside its square
    (catalog/ink.py, the right inset of its ink).

    The title starts ``label_gap`` after the tab, which reads right beside a
    glyph that fills its square. A narrow one -- Azure's subscription key,
    10 of its 16 px wide -- left half again that space before the title, so
    the title moves in by the glyph's own air and every title starts about
    as far from the ink before it. A glyph that fills its square, or one the
    table does not know, moves nothing. Both renderers read this number:
    builders/render.py for the picture, the editor through the frame's
    ``labelPull`` (editor/artwork.py, runtime 14-shapes.js).

    Only on a paper tab, where the glyph's ink is the first thing drawn
    before the title. A tab painted the frame's colour (Databricks') is a
    solid square whatever glyph sits in it: the square's edge is what the
    title is read against, and pulling the title in crowded it against the
    square."""
    if not paper_tab:
        return 0
    insets = ink.profile(artwork)
    return round(glyph * insets[1]) if insets else 0


def frame_glyph_artwork(kind: str) -> bytes:
    """The generic glyph's artwork, the one both renderers measure its ink on."""
    return frame_glyph_svg(kind, "currentColor").encode("utf-8")


def frame_glyph_symbol_id(kind: str) -> str:
    """The ``<symbol>`` id the static picture gives a kind's generic glyph."""
    return f"frame-glyph-{kind}"


def frame_glyph_symbol(kind: str) -> str:
    """The generic glyph as a ``<symbol>`` for an SVG's defs, stroked in
    currentColor so the ``<use>`` in each tab sets the ink.

    A symbol and a use, the same construct a vendor badge takes: every tool
    that reads an exported picture -- the checker, the metadata stripper, the
    viewBox parser -- assumes one root element and no nested groups inside a
    frame, and this keeps the cluster layer flat.
    """
    doc = _glyphs()
    return (
        f'<symbol id="{frame_glyph_symbol_id(kind)}" viewBox="{doc.view_box}" '
        f"{_glyph_style('currentColor')}>{frame_glyph_body(kind)}</symbol>"
    )
