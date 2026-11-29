"""A caption's halo is the ground it stands on; a step reads on a dark canvas.

Two faults the plain-caption look brought to every diagram, not just the one
it was tuned on:

* A caption's halo was always the paper. On a tinted frame (every Azure
  subnet) that drew a white box round each letter, a
  black one on the dark canvas: the chip the plain caption was meant to
  drop. The halo is now the ground of the smallest tinted frame round the
  caption (``FramePaint.ground``), in both renderers.
* A step's badge took the vendor's step colour on any canvas. A dark step
  colour (the full edition's AWS squid ink stood 1.3:1) disappears on the dark
  ground once the grey chip under the caption is gone, and the step list
  stayed a white panel there. On a dark
  canvas the colour is lifted to ``step.dark_contrast`` and the page carries
  the list's dark look, both worked out where the static picture works
  them out.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from infragram.author import Diagram, Edge
from infragram.builders import captions, metrics
from infragram.builders.architecture import load_style, load_theme
from infragram.builders.frame_style import frame_paint
from infragram.editor.bundle import RUNTIME
from infragram.exports import render_project_html, render_project_svg
from infragram.exports.palette import dark
from infragram.nodes import reset_ids
from infragram.nodes.azure import compute
from infragram.nodes.frames import azure as az
from infragram.themes.colour import contrast

FRAMES = [
    (0, 0, 400, 300, "#eef6f6"),
    (40, 40, 120, 80, "#e8f1fb"),
    (200, 40, 150, 200, ""),
]


def test_a_caption_on_a_tinted_frame_takes_its_ground() -> None:
    assert captions.ground_at(60, 60, FRAMES, "#ffffff") == "#e8f1fb", "the smallest round it"
    assert captions.ground_at(300, 280, FRAMES, "#ffffff") == "#eef6f6"
    # a frame with no fill says nothing about the ground: the one under it does
    assert captions.ground_at(250, 100, FRAMES, "#ffffff") == "#eef6f6"


def test_a_caption_on_the_paper_keeps_the_paper() -> None:
    assert captions.ground_at(500, 500, FRAMES, "#ffffff") == "#ffffff"
    assert captions.ground_at(10, 10, [], "#141414") == "#141414"


def test_the_ground_is_the_tint_laid_over_the_paper() -> None:
    style, theme = load_style("azure"), load_theme("azure")
    subnet = frame_paint(style.cluster, theme, "subnet-private")
    assert subnet.fill != "none", "the private subnet is a tinted frame"
    assert subnet.ground not in ("", theme["paper"])
    night = frame_paint(style.cluster, dark(theme), "subnet-private")
    assert night.ground not in (subnet.ground, dark(theme)["paper"])
    assert frame_paint(style.cluster, theme, "network").ground == "", (
        "no fill, no ground of its own"
    )


def _subnet_with_a_caption():
    reset_ids()
    with Diagram("Ground", "A caption inside a tinted subnet.", slug="ground") as diagram:
        with az.Cloud("Azure"), az.VNet("VNet"), az.Subnet("Private").row():
            cluster = compute.VirtualMachine("App server", "web")
            service = compute.VirtualMachine("Web service", "tasks")
        service >> Edge("runs in") >> cluster
    return diagram.to_project()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_static_picture_haloes_a_caption_in_the_frame_s_ground(theme: str) -> None:
    svg = render_project_svg(_subnet_with_a_caption(), theme=theme)
    caption = re.search(r'<text [^>]*data-caption-edge="[^"]+"[^>]*>runs in</text>', svg)
    assert caption, "the caption is drawn"
    halo = re.search(r'stroke="([^"]+)"', caption.group(0)).group(1)
    palette = load_theme("azure") if theme == "light" else dark(load_theme("azure"))
    expected = frame_paint(load_style("azure").cluster, palette, "subnet-private").ground
    assert halo == expected
    assert halo != palette["paper"]


def test_the_runtime_picks_the_same_ground() -> None:
    """The runtime's captionGround against ground_at, light and dark, with a
    frame a person recoloured passed over."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is needed to compare the two implementations")
    source = (RUNTIME / "14-shapes.js").read_text(encoding="utf-8")
    pure = source[source.index("  const captionGround") : source.index("  const edgeLabelMarkup")]
    boundaries = [
        {
            "x": 0,
            "y": 0,
            "width": 400,
            "height": 300,
            "fill": "rgba(1,2,3,.1)",
            "ground": "#eef6f6",
            "dark": {"ground": "#22302f"},
        },
        {
            "x": 40,
            "y": 40,
            "width": 120,
            "height": 80,
            "fill": "rgba(1,2,3,.1)",
            "ground": "#e8f1fb",
            "dark": {"ground": "#1f2a35"},
        },
        {"x": 200, "y": 40, "width": 150, "height": 200, "fill": "none", "ground": "#ffffff"},
        {
            "x": 60,
            "y": 50,
            "width": 20,
            "height": 20,
            "fill": "rgba(1,2,3,.1)",
            "ground": "#000000",
            "style": {"fill": "#ff0000"},
        },
    ]
    points = [(60, 60), (300, 280), (250, 100), (500, 500), (65, 55)]
    script = (
        "let night=false;const darkCanvas=()=>night;const boundaryIsVisible=()=>true;"
        f"const state={{boundaries:{json.dumps(boundaries)}}};\n{pure}\n"
        f"const points={json.dumps(points)};const out=[];"
        "for (const n of [false,true]) { night=n; out.push(points.map(([x,y])=>captionGround(x,y,'PAPER'))); }"
        "process.stdout.write(JSON.stringify(out));"
    )
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    light, night = json.loads(result.stdout)

    def frames(dark_canvas: bool) -> list[tuple[float, float, float, float, str]]:
        out = []
        for frame in boundaries:
            drawn = {**frame, **frame.get("dark", {})} if dark_canvas else frame
            if drawn.get("style") or drawn["fill"] == "none":
                continue
            out.append((drawn["x"], drawn["y"], drawn["width"], drawn["height"], drawn["ground"]))
        return out

    assert light == [captions.ground_at(x, y, frames(False), "PAPER") for x, y in points]
    assert night == [captions.ground_at(x, y, frames(True), "PAPER") for x, y in points]
    assert light[4] == "#e8f1fb", "the recoloured frame is passed over"


def test_a_step_badge_holds_its_contrast_on_the_dark_canvas() -> None:
    floor = float(metrics.step()["dark_contrast"])
    for provider in ("azure", "databricks", "onprem", "kubernetes", "generic"):
        light, night = load_theme(provider), dark(load_theme(provider))
        for second in (False, True):
            assert light.step_mark(second).color == (
                light.step_second.color if second and light.step_second else light.step_color
            ), "a light picture keeps the vendor's step colour exactly"
            lifted = night.step_mark(second).color
            assert (contrast(lifted, night["paper"]) or 0) >= floor, (provider, second, lifted)
            # the number on it stays white and readable
            assert (contrast(lifted, "#ffffff") or 0) >= 3, (provider, second, lifted)


def test_the_page_carries_the_dark_steps_the_static_picture_draws() -> None:
    project = _subnet_with_a_caption()
    html = render_project_html(project)
    state = json.loads(
        re.search(r'id="infragram-editor-state"[^>]*>(.*?)</script>', html, re.S).group(1)
    )
    night = dark(load_theme("azure"))
    assert state["stepMarksDark"]["main"]["color"] == night.step_mark().color
    assert state["stepMarksDark"]["second"]["color"] == night.step_mark(second=True).color
    assert state["stepListDark"]["fill"] == night["paper"]
    assert state["stepListDark"]["ink"] == night["ink"]
    subnet = next(frame for frame in state["boundaries"] if frame["name"] == "Private")
    assert subnet["ground"] and subnet["dark"]["ground"] != subnet["ground"]


def test_the_runtime_themes_the_step_list_it_was_handed() -> None:
    """The list is drawn into the page on paper; the runtime repaints its
    panel, words and badges for a dark canvas and puts them back."""
    source = (RUNTIME / "15-overlays.js").read_text(encoding="utf-8")
    assert "const themeStepList" in source
    body = source[source.index("  const placeStepList") :]
    assert "themeStepList(list)" in body[: body.index("};")]
    shapes = (RUNTIME / "14-shapes.js").read_text(encoding="utf-8")
    assert "darkCanvas() && state.stepMarksDark" in shapes
