"""A frame's title starts as far from its glyph's ink, whatever the glyph.

The subscription frame's key is 10 of its 16 px wide and was centred in a
square tab, so the space between the key and the title was about half again
the tenant frame's, whose glyph fills its square. The title now moves in by
the air the glyph leaves on its right (frame_style.title_pull), in the
picture and on the canvas alike.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from infragram.builders import metrics
from infragram.builders.architecture import load_style, load_theme
from infragram.builders.frame_style import _glyphs, frame_glyph_artwork, frame_paint, title_pull
from infragram.catalog import ink
from infragram.editor.artwork import _badge_artwork, frame_visual
from infragram.editor.bundle import RUNTIME
from infragram.exports import render_project_html, render_project_svg
from infragram.projects import CloudProject

HUB_SPOKE = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "infragram-azure"
    / "assets"
    / "templates"
    / "cloud"
    / "azure-hub-spoke-landing-zone.infragram.json"
)
FRAME = metrics.load().frame


def _ink_gap(kind: str) -> float:
    """The space between the glyph's ink and the title, in px."""
    style = load_style("azure")
    cs = style.cluster
    visual = frame_visual(cs, load_theme("azure"), kind)
    insets = ink.profile(_badge_artwork(cs.icon_for(kind))) or [0, 0, 0, 0]
    right_air = cs.label_icon * insets[1]
    return right_air + FRAME.icon_inset + FRAME.label_gap - int(visual["labelPull"])


def test_the_subscription_title_sits_as_near_its_key_as_a_full_glyphs_title() -> None:
    assert (
        frame_visual(load_style("azure").cluster, load_theme("azure"), "subscription")["labelPull"]
        == 3
    )
    full = FRAME.icon_inset + FRAME.label_gap  # a glyph that fills its square
    assert abs(_ink_gap("subscription") - full) <= 0.5
    assert abs(_ink_gap("resource-group") - full) <= 0.5


def test_a_glyph_that_fills_its_square_moves_nothing() -> None:
    assert title_pull(None, 16) == 0
    assert title_pull(b"<svg/>", 16) == 0  # not in the table: fills its square


def test_the_picture_and_the_canvas_seat_every_title_alike() -> None:
    project = CloudProject.load(HUB_SPOKE)
    html = render_project_html(project)
    found = re.search(r'id="infragram-editor-state"[^>]*>(.*?)</script>', html, re.DOTALL)
    assert found is not None
    boundaries = json.loads(found.group(1))["boundaries"]
    svg = render_project_svg(project)
    pulled = 0
    for boundary in boundaries:
        pull = int(boundary.get("labelPull") or 0)
        pulled += pull > 0
        title = re.search(
            rf'<text x="{boundary["x"] + FRAME.tab + FRAME.label_gap - pull:g}" '
            r'y="[\d.]+"[^>]*text-anchor="start">' + re.escape(boundary["name"]) + "<",
            svg,
        )
        assert title, f"{boundary['name']}: the picture seats the title elsewhere"
    assert pulled, "the template has a subscription to pull in"
    # and the runtime reads the same number
    shapes = (RUNTIME / "14-shapes.js").read_text(encoding="utf-8")
    assert "FRAME.labelGap - labelPull" in shapes


def test_every_generic_glyph_is_measured() -> None:
    """The ink table knows every generic glyph (scripts/tools/ink-profiles.py
    measures them), so no title is left out of the rule for want of one."""
    table = ink.load_table()
    for kind in [*_glyphs().glyphs, ""]:
        assert ink.artwork_key(frame_glyph_artwork(kind)) in table.profiles, kind or "default"


def test_a_title_beside_a_coloured_tab_moves_nothing() -> None:
    """Databricks' glyphs are narrow, but its tab is painted the frame's
    colour: the square is what the title stands beside, so it keeps its
    place (b569cd9 pulled these one or two pixels into the square's edge)."""
    cs, theme = load_style("databricks").cluster, load_theme("databricks")
    for kind in ("group", "workspace"):
        assert not frame_paint(cs, theme, kind).paper_tab
        assert frame_visual(cs, theme, kind)["labelPull"] == 0
    assert title_pull(b"<svg/>", 16, paper_tab=False) == 0
