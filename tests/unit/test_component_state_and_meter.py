"""A component that is not serving draws faint; a panel cell can carry a scale.

Two small, general things a disaster recovery picture needed and the
renderers could not say: that a server is there but off until a failover
starts it (or running as a standby), and a cost as a value on a scale of
five. ``Element.state("standby" | "off")`` draws the artwork at the opacity
``render-metrics.json`` ``state`` gives, its name at full strength;
``section(..., meter=(2, 5))`` draws five dots, two filled. Both renderers
read the same numbers, and the legend names a state with a ``state:`` key.
"""

from __future__ import annotations

import json
import re
import runpy
from pathlib import Path

import pytest

from infragram.author import Diagram, Edge
from infragram.builders import metrics, panels
from infragram.editor.bundle import RUNTIME
from infragram.exports import render_project_html, render_project_svg
from infragram.nodes import Box, reset_ids
from infragram.nodes.infragram import compute, databases

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())


def _project():
    reset_ids()
    with Diagram(
        "States",
        "A live, a standby and an off server, and a cost.",
        slug="states",
        legend=[("dotted", "replication"), ("state:off", "off until failover")],
    ) as diagram:
        live = compute.VirtualMachine("Live", "serving")
        compute.VirtualMachine("Warm", "standby").state("standby")
        compute.VirtualMachine("Cold", "off").state("off")
        db = databases.GenericDatabase("Replica", "standby").state("standby")
        Box("Recovery").section("RTO", "minutes").section("Cost", meter=(2, 5))
        live >> Edge("copies", kind="dotted") >> db
    return diagram.to_project()


def _node(svg: str, name: str) -> str:
    match = re.search(rf'<g [^>]*data-node="{name.lower()}"[^>]*>.*?</g>', svg, re.S)
    assert match, name
    return match.group(0)


def test_the_state_is_kept_as_an_attribute_and_live_writes_nothing() -> None:
    reset_ids()
    server = compute.VirtualMachine("App").state("off")
    assert server.attributes["state"] == "off"
    assert "state" not in server.state("live").attributes
    with pytest.raises(ValueError, match="state is one of live, standby, off"):
        compute.VirtualMachine("App").state("asleep")


def test_the_static_picture_draws_the_artwork_faint_and_the_name_whole() -> None:
    svg = render_project_svg(_project())
    standby, off = metrics.state().standby, metrics.state().off
    assert 0 < off < standby < 1
    live = _node(svg, "live")
    assert "opacity=" not in live.split("<text")[0] and "data-state" not in live
    warm, cold = _node(svg, "warm"), _node(svg, "cold")
    # The artwork is the <use> that is not the backing: a faint bare glyph
    # now stands on a copy of its own shape in its ground's colour, drawn
    # first, so the first <use> in the group is that copy, not the artwork
    # (test_a_faint_glyph_stands_on_its_own_shape_in_its_grounds_colour).
    artwork = r"<use (?![^>]*data-state-backing)[^>]*>"
    assert f'data-state="standby" opacity="{standby:g}"' in re.search(artwork, warm).group(0)
    assert f'data-state="off" opacity="{off:g}"' in re.search(artwork, cold).group(0)
    # only the artwork: the caption is drawn at full strength
    assert all("opacity" not in text for text in re.findall(r"<text[^>]*>", cold))


def test_a_faint_glyph_stands_on_its_own_shape_in_its_grounds_colour() -> None:
    """At an opacity, a bare glyph let the grid, a wire and a frame's tint
    show through its artwork. Under it is now a copy of the artwork flooded
    with its ground's colour, so it looks the same and blocks what is behind;
    a live glyph is drawn as ever."""
    svg = render_project_svg(_project())
    live, warm, cold = _node(svg, "live"), _node(svg, "warm"), _node(svg, "cold")
    assert "data-state-backing" not in live
    for group in (warm, cold):
        uses = re.findall(r"<use [^>]*>", group)
        assert len(uses) == 2 and "data-state-backing" in uses[0], "the backing comes first"
        backing, artwork = uses
        assert "opacity=" not in backing and 'data-state="' not in backing
        assert re.search(r'href="([^"]+)"', backing).group(1) == re.search(
            r'href="([^"]+)"', artwork
        ).group(1), "the backing is the artwork's own shape"
        assert all(
            re.search(rf'\s{name}="([^"]+)"', backing).group(1)
            == re.search(rf'\s{name}="([^"]+)"', artwork).group(1)
            for name in ("x", "y", "width", "height")
        )
        filter_id = re.search(r'filter="url\(#([^)]+)\)"', backing).group(1)
        definition = re.search(rf'<filter id="{filter_id}"[^>]*>(.*?)</filter>', svg)
        assert definition, "its filter is defined"
        assert 'operator="in"' in definition.group(1) and 'in2="SourceAlpha"' in definition.group(1)
    # on the canvas the ground is the paper a caption's halo takes there
    from infragram.builders import captions
    from infragram.exports.render import _scene_for

    halo = captions.chip(_scene_for(_project()).theme)[0]
    assert f'flood-color="{halo}"' in svg


def test_a_faint_glyph_on_a_tinted_frame_is_backed_with_the_tint() -> None:
    from importlib import import_module

    from infragram.builders import captions
    from infragram.exports.render import _scene_for
    from infragram.nodes.azure import compute as azure_compute
    from infragram.nodes.frames import azure

    # builders/__init__ exports the HTML render function under this name
    render = import_module("infragram.builders.render")
    reset_ids()
    with Diagram("Tint", slug="tint", display="icon") as diagram:
        with azure.Subnet("Standby subnet"):
            azure_compute.VirtualMachine("Cold", "off").state("off")
    project = diagram.to_project()
    svg = render_project_svg(project)
    scene = _scene_for(project)
    render.render_svg(scene)
    grounds = render._tinted_frames(scene)
    assert grounds, "the subnet is tinted"
    ground = grounds[0][4]
    assert ground != captions.chip(scene.theme)[0]
    backing = re.search(r"<use data-state-backing[^>]*>", svg)
    assert backing and render.state_backing_id(ground) in backing.group(0)


def test_a_meter_is_a_row_of_dots_the_first_filled() -> None:
    svg = render_project_svg(_project())
    meter = re.search(r'<g data-panel-meter="2/5"[^>]*>(.*?)</g>', svg)
    assert meter, "the cost is drawn as a meter"
    dots = re.findall(r"<circle [^>]*/>", meter.group(1))
    assert len(dots) == 5
    assert sum('fill="none"' not in dot for dot in dots) == 2, "two of five filled"
    centres = [float(re.search(r'cx="([\d.]+)"', dot).group(1)) for dot in dots]
    gaps = {round(b - a, 3) for a, b in zip(centres, centres[1:], strict=False)}
    P = metrics.panel()
    assert gaps == {P.meter_dot + P.meter_gap}


def test_a_meter_makes_room_for_itself() -> None:
    P = metrics.panel()
    plain = panels.Cell(title="Cost")
    scaled = panels.Cell(title="Cost", meter=(2, 5))
    assert panels.cell_height(scaled) == panels.cell_height(plain) + P.meter_line
    wide = panels.Cell(meter=(10, 10))
    assert panels.cell_need(wide) >= 10 * P.meter_dot + 9 * P.meter_gap + 2 * P.cell_pad_x


@pytest.mark.parametrize("bad", [(6, 5), (1, 0), (1, 11), (-1, 3), ("2", 5), (True, 5)])
def test_a_meter_out_of_its_scale_is_refused(bad) -> None:
    with pytest.raises(ValueError):
        panels.check_meter(bad, "cost")
    with pytest.raises(ValueError):
        Box("Recovery").section("Cost", meter=bad)


def test_the_legend_names_a_state_with_its_own_strength() -> None:
    svg = render_project_svg(_project())
    swatch = re.search(r'<path data-legend-state="off"[^>]*/>', svg)
    assert swatch and f'opacity="{metrics.state().off:g}"' in swatch.group(0)
    assert "off until failover" in svg


def test_the_page_carries_the_state_and_the_meter_the_runtime_draws() -> None:
    html = render_project_html(_project())
    state = json.loads(
        re.search(r'id="infragram-editor-state"[^>]*>(.*?)</script>', html, re.S).group(1)
    )
    nodes = {node["name"]: node for node in state["nodes"]}
    assert nodes["Cold"]["attributes"]["state"] == "off"
    assert "state" not in nodes["Live"]["attributes"]
    cells = [cell for row in nodes["Recovery"]["attributes"]["sections"] for cell in row]
    assert {"title": "Cost", "lines": [], "meter": [2, 5]} in cells
    shapes = (RUNTIME / "14-shapes.js").read_text(encoding="utf-8")
    assert shapes.count("${statePaint(node)}") == 2, "a card or glyph, and a panel"
    assert "data-panel-meter" in shapes and "meterWidth(cellMeter(cell))" in shapes
    numbers = (RUNTIME / "03-metrics.js").read_text(encoding="utf-8")
    assert "METRICS.state" in numbers
    legend = (RUNTIME / "15-overlays.js").read_text(encoding="utf-8")
    assert "kind.startsWith('state:')" in legend and "type: 'state'" in legend


@pytest.mark.parametrize("example", ["azure_dr_strategies"])
def test_the_dr_examples_draw_every_state_and_every_cost(example: str) -> None:
    namespace = runpy.run_path(str(ROOT / "examples" / f"{example}.py"))
    svg = render_project_svg(namespace["diagram"].to_project())
    assert svg.count('data-state="off"') >= 8
    assert svg.count('data-state="standby"') >= 6
    assert sorted(re.findall(r'data-panel-meter="(\d)/5"', svg)) == ["1", "2", "3", "4", "5"]
