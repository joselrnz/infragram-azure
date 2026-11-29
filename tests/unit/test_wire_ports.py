"""Wires that meet one side of a node each meet it at their own point.

A node used to offer one connection point a side, so every wire on a side
left from, or arrived at, the same point: two wires leaving one card read as
one wire that forks, two arriving at one as one wire that merges. In the AI
platform example the merchant's "static" and "app + API" wires left the
glyph as one, and "app + API" and the MCP wire met CloudFront as one.

Now each wire on a shared side takes its own point (render.py
``_port_plan``; the runtime's ``fanPorts``): ``router.port_gap`` apart about
the side's one point, within the side's usable stretch (a bare glyph's ink),
ordered by where the other ends stand so they do not cross.
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

from infragram.builders import metrics
from infragram.builders.architecture import load_theme
from infragram.builders.scene import Node, Scene, Style
from infragram.catalog import ink
from infragram.cli.user.compose import project_from_spec
from infragram.editor.bundle import runtime_script
from infragram.exports.render import _scene_for
from infragram.nodes import reset_ids

render = importlib.import_module("infragram.builders.render")
ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())
GAP = float(metrics.router()["port_gap"])


@pytest.fixture(autouse=True)
def _fresh_routes():
    render._ROUTE_CACHE.clear()
    reset_ids()


def _scene(*nodes: Node) -> Scene:
    scene = Scene(slug="ports", theme=load_theme("azure"), title="Ports", desc="", style=Style())
    for node in nodes:
        scene.root.children.append(node)
    return scene


def _card(name: str, x: int, y: int, width: int = 208, height: int = 64) -> Node:
    return Node(name=name, ref=name, x=x, y=y, width=width, height=height)


def _ends(scene: Scene, link) -> tuple:
    route = render._route_for(link, scene)
    return route.corners[0], route.corners[-1], route.sides


def test_two_wires_leaving_one_side_take_their_own_points_in_order() -> None:
    hub = _card("hub", 0, 200)
    upper, lower = _card("upper", 600, 0), _card("lower", 600, 400)
    scene = _scene(hub, upper, lower)
    # declared lower first: the order comes from where the other ends stand
    to_lower = scene.link(hub, lower)
    to_upper = scene.link(hub, upper)
    (a, _, sides_a), (b, _, sides_b) = _ends(scene, to_upper), _ends(scene, to_lower)
    assert sides_a[0] == sides_b[0] == "right"
    assert a.x == b.x == hub.x + hub.width
    middle = hub.y + hub.height / 2
    assert (a.y, b.y) == (middle - GAP / 2, middle + GAP / 2), "higher wire, higher point"


def test_two_wires_arriving_at_one_side_do_not_merge() -> None:
    target = _card("target", 600, 200)
    left_top, left_low = _card("a", 0, 0), _card("b", 0, 400)
    scene = _scene(target, left_top, left_low)
    first, second = scene.link(left_low, target), scene.link(left_top, target)
    (_, low_end, _), (_, top_end, _) = _ends(scene, first), _ends(scene, second)
    assert low_end != top_end
    assert top_end.y < low_end.y
    assert abs(low_end.y - top_end.y) == GAP


def test_many_wires_share_a_short_side_evenly_and_stay_on_it() -> None:
    hub = _card("hub", 0, 300, height=64)
    others = [_card(f"t{i}", 700, i * 140) for i in range(6)]
    scene = _scene(hub, *others)
    links = [scene.link(hub, other) for other in others]
    starts = sorted(_ends(scene, link)[0].y for link in links)
    assert len(set(starts)) == len(starts), "every wire its own point"
    steps = {round(b - a, 6) for a, b in zip(starts, starts[1:], strict=False)}
    assert len(steps) == 1, f"evenly spaced, got {steps}"
    low, high = hub.y + GAP / 2, hub.y + hub.height - GAP / 2
    assert low <= starts[0] and starts[-1] <= high, (starts, low, high)


def test_a_lone_wire_keeps_the_sides_middle() -> None:
    a, b = _card("a", 0, 0), _card("b", 600, 0)
    scene = _scene(a, b)
    start, end, _ = _ends(scene, scene.link(a, b))
    assert start.y == end.y == a.y + a.height / 2


def test_ink_span_is_the_stretch_the_drawing_reaches() -> None:
    line = "." * 4 + "A" * 25 + "." * 4
    code = "|".join([line, "A" * 33, "A" * 33, "A" * 33])
    assert ink.usable_span(code, "left") == (4 / 32, 28 / 32)
    assert ink.usable_span(code, "right") == (0.0, 1.0)
    assert ink.usable_span("", "left") is None
    # the middle of that stretch is the side's one point
    assert ink.usable_middle(code, "left") == 16 / 32


def _ai_platform():
    project = project_from_spec(ROOT / "examples" / "azure_ai_platform.py")
    scene = _scene_for(project)
    return scene, {(link.source.name, link.label): link for link in scene.links}


def test_the_merchants_two_wires_leave_the_glyph_apart() -> None:
    """The picture the owner saw: "static" and "app + API" left one point."""
    scene, links = _ai_platform()
    static = render._route_for(links[("Merchant, agency", "static")], scene)
    app = render._route_for(links[("Merchant, agency", "app + API")], scene)
    assert static.sides[0] == app.sides[0] == "right"
    assert static.corners[0] != app.corners[0]
    assert static.corners[0].y < app.corners[0].y, "the landing site is higher up"
    merchant = links[("Merchant, agency", "static")].source
    _, top, glyph = render.glyph_square(merchant, scene.style)
    assert top <= static.corners[0].y and app.corners[0].y <= top + glyph


def test_app_and_mcp_meet_front_door_apart() -> None:
    scene, links = _ai_platform()
    app = render._route_for(links[("Merchant, agency", "app + API")], scene)
    mcp = next(
        render._route_for(link, scene) for (_, label), link in links.items() if label == "MCP"
    )
    assert app.sides[1] == mcp.sides[1] == "left"
    assert app.corners[-1].y < mcp.corners[-1].y, "the merchant is higher up"


def test_the_editor_plans_ports_by_the_same_rule() -> None:
    runtime = runtime_script()
    for marker in (
        "const fanPorts",
        "const sideSpan",
        "const inkSpan",
        "ROUTE.portGap",
        "METRICS.router.port_gap",
        "return fanPorts(resolved);",
    ):
        assert marker in runtime, marker
    # the second pass plans the points again for the sides every wire settled on
    render_graph = runtime[runtime.index("const renderGraph") :]
    first = render_graph.index("edges.forEach(item => connectorPath(item));")
    assert render_graph.index("fanPorts(edges);", first) < render_graph.index("spreadLanes(edges);")
    # the lanes that held twin wires apart are gone: their own points do it
    assert "parallelLane" not in runtime and "laneCorner" not in runtime
    assert re.search(r"\blane\b", str(metrics.router().keys())) is None
