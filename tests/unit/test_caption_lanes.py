"""Captioned wires get the room their captions need.

Between two frames that several captioned wires join, each takes a lane of the
corridor and the captions had nowhere left: in the self-hosted CI/CD example
drawn as cards, a wire ran through a caption nine times. The layout widens
such a corridor by a port gap for each wire beyond the first
(``_reserve_caption_room`` in builders/scene.py), and where wires bundle on
one line a captioned wire takes the outer lane of the ones that turn its way
(``routing.spread``; the runtime's ``spreadWires``), where its caption has
room off the others.
"""

from __future__ import annotations

import pytest

from infragram.author import Diagram, Edge
from infragram.builders.architecture import from_topology, load_style, load_theme
from infragram.builders.routing import Point, spread
from infragram.editor.bundle import runtime_script
from infragram.nodes import Group, _scope, infragram as shared, reset_ids

KNOBS = {"gap": 8.0, "least": 4.0, "end": 12.0, "reach": 48.0, "band": 4.0}


@pytest.fixture(autouse=True)
def _clean():
    _scope.reset()
    reset_ids()
    yield
    _scope.reset()


def _bundle(x: float) -> list[Point]:
    # up from a card, along y=100, up to another: both ends turn up
    return [Point(x, 0), Point(x, 100), Point(400 - x, 100), Point(400 - x, 0)]


def test_a_captioned_wire_takes_the_outer_lane_of_a_bundle() -> None:
    wires = [_bundle(100), _bundle(110), _bundle(120)]
    plain = spread(wires, [], [], **KNOBS)
    lanes = [wire[1].y for wire in plain]
    # by index, the last wire takes the lane furthest down the bundle
    assert lanes[2] == max(lanes), lanes
    captioned = spread(wires, [], [], captioned=[False, False, True], **KNOBS)
    lanes = [wire[1].y for wire in captioned]
    # its ends turn up: the outer lane is the top one
    assert lanes[2] == min(lanes), lanes


def _gap(wires: int) -> float:
    with Diagram("Corridor", "Two groups that several wires join.", slug="corridor") as diagram:
        with Group("Left").column().keep_order():
            sources = [shared.compute.VirtualMachine(f"source {n}") for n in range(3)]
        with Group("Right").column().keep_order():
            targets = [shared.compute.VirtualMachine(f"target {n}") for n in range(3)]
        for n in range(wires):
            sources[n] >> Edge("push branch") >> targets[n]
    project = diagram.to_project()
    scene = from_topology(
        project.topology,
        load_theme("azure"),
        slug=project.slug,
        title=project.title,
        desc=project.description,
        style=load_style("azure"),
    )
    left, right = (cl for cl in scene.root.clusters() if cl.label in ("Left", "Right"))
    if left.x > right.x:
        left, right = right, left
    return right.x - (left.x + left.width)


def test_a_corridor_widens_for_every_wire_through_it() -> None:
    one, three = _gap(1), _gap(3)
    assert three - one >= 2 * 16, (one, three)


def test_the_editor_orders_lanes_by_the_same_rule() -> None:
    runtime = runtime_script()
    assert "const spreadWires = (wires, boxes, rails, captioned = [])" in runtime
    assert "captioned[runs[i][4]]" in runtime
    assert "edges.map(item => Boolean(item.edge.label))" in runtime
