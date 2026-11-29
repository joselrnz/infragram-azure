"""A brand mark can be seen on white paper and on the dark canvas.

A brand mark is drawn in the brand's own colour, and a graphic needs 3:1
against its ground. About sixty brand colours stood under that on white --
Hadoop's sky blue, ScyllaDB's aqua, Snort's pink and Synology's grey near
2:1 or below -- and the dark brands (Helm's navy, Confluence's slate) all
but vanished on the dark canvas. The gallery now records each pale colour
darkened, hue kept, to the first step that holds ``brand.light_contrast``
beside the brand's own; a dark canvas lifts a colour under
``brand.dark_contrast`` the way it lifts a step's colour (Theme.brand_mark),
and both renderers draw the lifted colour.
"""

from __future__ import annotations

import base64
import colorsys
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from infragram.author import Diagram
from infragram.builders import metrics
from infragram.builders.architecture import load_theme
from infragram.builders.ink import readable
from infragram.catalog.components import _primitive_colours
from infragram.editor import load_sidebar_catalog
from infragram.editor.bundle import RUNTIME
from infragram.exports import render_project_html, render_project_svg
from infragram.exports.palette import dark
from infragram.nodes import reset_ids
from infragram.nodes.infragram.analytics import BrandHadoop
from infragram.nodes.infragram.containers import BrandHelm
from infragram.paths import skill_references
from infragram.themes.colour import contrast, hex_rgb

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())
WHITE = "#ffffff"


def _build_icons():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(
        "infragram_build_icons_brand", ROOT / "scripts" / "build" / "icons.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _hls(colour: str) -> tuple[float, float, float]:
    rgb = hex_rgb(colour)
    assert rgb is not None
    return colorsys.rgb_to_hls(*(channel / 255 for channel in rgb))


def _grounds(palette: str) -> tuple[str, str]:
    night = dark(load_theme("onprem"), palette)
    return night.paper, night.paper_2


def test_no_brand_mark_is_under_3_to_1_on_white() -> None:
    floor = float(metrics.brand().light_contrast)
    assert floor >= 3
    colours = _primitive_colours()
    assert len(colours) > 150, "the gallery's Colour lines were read"
    pale = {slot: colour for slot, colour in colours.items() if contrast(colour, WHITE) < floor}
    assert not pale, pale


@pytest.mark.parametrize("palette", ["dark", "darker"])
def test_no_brand_mark_is_under_3_to_1_on_the_dark_canvas(palette: str) -> None:
    """On both dark palettes, against the canvas and a card's face: the
    colour the page carries is the one lifted for the dark canvas."""
    floor = float(metrics.brand().dark_contrast)
    assert floor >= 3
    night = dark(load_theme("onprem"))
    faint = {}
    for slot, colour in _primitive_colours().items():
        drawn = night.brand_mark(colour)
        for ground in _grounds(palette):
            if contrast(drawn, ground) < floor:
                faint[slot] = (colour, drawn, ground)
    assert not faint, faint


def test_a_pale_brand_is_darkened_only_as_far_as_it_must_be() -> None:
    """Only the colours under the floor change, hue and saturation kept, to
    the first lightness that holds it; the brand's own stays in BRAND_COLOURS
    and the gallery names both."""
    icons = _build_icons()
    floor = float(metrics.brand().light_contrast)
    gallery = (skill_references() / "primitive-icons.md").read_text(encoding="utf-8")
    changed = 0
    for slot, own in icons.BRAND_COLOURS.items():
        drawn = _primitive_colours()[slot]
        if contrast(own, WHITE) >= floor:
            assert drawn == own, slot
            continue
        changed += 1
        assert drawn == readable(own, WHITE, floor).upper(), slot
        (hue, light, sat), (hue2, light2, sat2) = _hls(own), _hls(drawn)
        assert light2 < light, slot
        # hue and saturation survive the 8-bit rounding of the darker colour
        assert abs(hue - hue2) < 0.02 or sat < 0.05, slot
        assert abs(sat - sat2) < 0.08, slot
        assert (
            f"Colour: {drawn} (the brand's own {own}, darkened to hold 3:1 on white)" in gallery
        ), slot
    assert changed >= 13, "Synology, Hadoop, ScyllaDB, Snort, Timescale, LangChain and more"
    assert _primitive_colours()["hadoop"] != icons.BRAND_COLOURS["hadoop"]


def test_the_dark_lift_keeps_the_hue_and_leaves_a_colour_that_reads() -> None:
    night = dark(load_theme("onprem"))
    floor = float(metrics.brand().dark_contrast)
    helm = _primitive_colours()["helm"]
    lifted = night.brand_mark(helm)
    assert lifted != helm and contrast(helm, night.paper) < floor
    assert abs(_hls(helm)[0] - _hls(lifted)[0]) < 0.02, "Helm stays blue"
    # a colour that already reads is left alone, and paper never lifts
    claude = _primitive_colours()["claude"]
    assert night.brand_mark(claude) == claude
    assert load_theme("onprem").brand_mark(helm) == helm


def _brands():
    reset_ids()
    with Diagram("Brands", "Two brand marks.", slug="brands") as diagram:
        BrandHelm("Helm", "charts")
        BrandHadoop("Hadoop", "batch")
    return diagram.to_project()


def test_the_static_picture_draws_a_dark_brand_lifted_and_unfiltered() -> None:
    project = _brands()
    helm = _primitive_colours()["helm"]
    hadoop = _primitive_colours()["hadoop"]
    lifted = dark(load_theme("onprem")).brand_mark(helm)
    night = render_project_svg(project, theme="dark")
    assert lifted in night and helm not in night
    # the lifted copy holds its contrast; it is not turned over as well
    assert 'filter="url(#infragram-ink-on-dark)"' not in night
    paper = render_project_svg(project, theme="light")
    assert helm in paper and hadoop in paper and lifted not in paper


def test_the_page_carries_the_lift_the_static_picture_draws() -> None:
    html = render_project_html(_brands())
    state = json.loads(
        re.search(r'id="infragram-editor-state"[^>]*>(.*?)</script>', html, re.S).group(1)
    )
    helm = _primitive_colours()["helm"]
    lifted = dark(load_theme("onprem")).brand_mark(helm)
    nodes = {node["name"]: node for node in state["nodes"]}
    assert nodes["Helm"]["iconDark"] == [helm, lifted]
    assert helm.encode() in base64.b64decode(nodes["Helm"]["iconUri"].partition(",")[2])
    assert "iconDark" not in nodes["Hadoop"], "a colour that reads is drawn as it is"


def test_the_sidebar_carries_the_lift_for_a_mark_dropped_on_the_canvas() -> None:
    # the shared marks travel with every library's sidebar: this edition's is Azure's
    catalog = load_sidebar_catalog("azure")
    marks = {
        component.id: component
        for category in catalog.categories
        for component in category.components
        if component.brand
    }
    assert marks["brand-helm"].brand == _primitive_colours()["helm"]
    from infragram.editor.sidebar import _library_payload

    payload = _library_payload((catalog,), ("azure",))
    components = [c for c in payload["components"] if c.get("iconDark")]
    assert {c["serviceId"] for c in components} >= {"brand-helm", "brand-confluence"}
    for component in components:
        own, lifted = component["iconDark"]
        assert dark(load_theme("onprem")).brand_mark(own) == lifted
        assert own.encode() in base64.b64decode(component["iconUri"].partition(",")[2])


def test_the_runtime_swaps_in_the_lift_it_was_handed() -> None:
    theme = (RUNTIME / "08-theme-and-layout.js").read_text(encoding="utf-8")
    assert "const drawnIconUri = item =>" in theme
    body = theme[theme.index("const drawnIconUri") :]
    assert "darkCanvas()" in body[: body.index("};")]
    assert "inkIsDark.set(lifted, false)" in body[: body.index("};")]
    shapes = (RUNTIME / "14-shapes.js").read_text(encoding="utf-8")
    assert shapes.count("drawnIconUri(node)") == 2, "a card or glyph, and a panel"
    assert "inkFilter(node.iconUri)" not in shapes
    downloads = (RUNTIME / "29-downloads.js").read_text(encoding="utf-8")
    assert "drawnIconUri(node)" in downloads
