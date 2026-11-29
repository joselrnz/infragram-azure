"""A wire aimed at a group ends on the group's border.

``a >> Edge("x") >> group`` used to land on the card inside the frame nearest
the other end, so in the AI platform example the internet gateway's wire to
"External services" reached the OpenAI mark and read as "only OpenAI". Now
the wire meets the frame's border, arrowhead on the border, and a wire out of
a group leaves from its border, in both renderers (render.py ``_ends``; the
runtime's ``frameEnd``). The card a frame's wire is seated on stays the
wire's end for the editor's selection and the draw.io export; a wire between
a frame and something inside it still ends on a card.
"""

from __future__ import annotations

import importlib
import importlib.util
from pathlib import Path

import pytest

from infragram.author import Diagram, Edge
from infragram.cli.user.compose import project_from_spec
from infragram.editor.bundle import runtime_script
from infragram.editor.state import _editor_state
from infragram.exports import render_project_svg
from infragram.exports.render import _scene_for
from infragram.nodes import infragram as shared, reset_ids
from infragram.nodes.azure import compute
from infragram.nodes.frames import azure as frames

render = importlib.import_module("infragram.builders.render")
ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())


@pytest.fixture(autouse=True)
def _fresh():
    reset_ids()
    render._ROUTE_CACHE.clear()


def _checker():
    path = ROOT / "skills" / "infragram-azure" / "scripts" / "project_check.py"
    spec = importlib.util.spec_from_file_location("project_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _on_border(point, cl) -> str | None:
    """Which side of the frame's box the point sits on, or None."""
    left, top, right, bottom = cl.x, cl.y, cl.x + cl.width, cl.y + cl.height
    if top <= point.y <= bottom:
        if abs(point.x - left) < 0.01:
            return "left"
        if abs(point.x - right) < 0.01:
            return "right"
    if left <= point.x <= right:
        if abs(point.y - top) < 0.01:
            return "top"
        if abs(point.y - bottom) < 0.01:
            return "bottom"
    return None


def _into_frame():
    with Diagram("Wire to a frame", "A wire aimed at a frame", slug="wire-to-frame") as diagram:
        users = shared.identity.PublicUsers("Users", "browsers")
        with frames.VNet("VNet") as vnet:
            compute.VirtualMachine("First card", "one")
            compute.VirtualMachine("Second card", "two")
            compute.VirtualMachine("Third card", "three")
        users >> Edge("into the VNet") >> vnet
    return diagram.to_project()


def _out_of_frame():
    with Diagram("Wire from a frame", "A wire out of a frame", slug="wire-from-frame") as diagram:
        with frames.VNet("VNet") as vnet:
            compute.VirtualMachine("First card", "one")
            compute.VirtualMachine("Second card", "two")
        outside = shared.identity.PublicUsers("Outside", "readers")
        vnet >> Edge("out of the VNet") >> outside
    return diagram.to_project()


def test_a_wire_aimed_at_a_frame_arrives_on_its_border() -> None:
    scene = _scene_for(_into_frame())
    (link,) = scene.links
    assert link.target_frame is not None and link.target_frame.label == "VNet"
    assert link.target in list(link.target_frame.walk()), "the seated card stays the target"
    route = render._route_for(link, scene)
    side = _on_border(route.corners[-1], link.target_frame)
    assert side == route.sides[1], (route.corners[-1], route.sides)
    # it arrives straight in, from outside the frame
    before = route.corners[-2]
    cl = link.target_frame
    assert not (cl.x < before.x < cl.x + cl.width and cl.y < before.y < cl.y + cl.height)
    # and no card in the frame is where it ends
    for card in cl.walk():
        box = render.Rect.around(card)
        end = route.corners[-1]
        assert not (box.left <= end.x <= box.right and box.top <= end.y <= box.bottom)


def test_a_wire_out_of_a_frame_leaves_from_its_border() -> None:
    scene = _scene_for(_out_of_frame())
    (link,) = scene.links
    assert link.source_frame is not None
    route = render._route_for(link, scene)
    assert _on_border(route.corners[0], link.source_frame) == route.sides[0]


def test_a_wire_into_its_own_frame_keeps_to_a_card() -> None:
    """Between a frame and a card inside it there is no outside to come from:
    the wire stays on the card it is seated on."""
    with Diagram("Inside", "A frame to its own card", slug="frame-inside") as diagram:
        with frames.VNet("VNet") as vnet:
            compute.VirtualMachine("First card", "one")
            inner = compute.VirtualMachine("Second card", "two")
        vnet >> Edge("down") >> inner
    scene = _scene_for(diagram.to_project())
    (link,) = scene.links
    assert link.source_frame is None
    assert render._ends(link) == (link.source, link.target)


def test_the_editor_is_told_which_end_is_a_frame() -> None:
    project = _into_frame()
    scene = _scene_for(project)
    state = _editor_state(project, scene, {})
    (edge,) = state["edges"]
    vnet = next(element for element in project.topology.walk() if element.name == "VNet")
    assert edge["targetFrame"] == vnet.id
    assert "sourceFrame" not in edge
    assert edge["target"] == scene.links[0].target.ref, "the seated card stays the target"


def test_both_frame_pictures_pass_the_checker() -> None:
    for project in (_into_frame(), _out_of_frame()):
        errors: list[str] = []
        _checker().check_svg(render_project_svg(project), errors, project.model_dump(mode="json"))
        assert errors == [], errors


def test_the_internet_gateways_wire_meets_the_external_services_border() -> None:
    """The owner's picture: the wire read as "only OpenAI"."""
    project = project_from_spec(ROOT / "examples" / "azure_ai_platform.py")
    scene = _scene_for(project)
    link = next(link for link in scene.links if link.label.startswith("HTTPS to engines"))
    assert link.target_frame is not None and link.target_frame.label == "External services"
    route = render._route_for(link, scene)
    assert _on_border(route.corners[-1], link.target_frame) == "left"
    # at the point of the side nearest the gateway's line, not its middle,
    # clear of the frame's title in the corner
    frame, start, end = link.target_frame, route.corners[0], route.corners[-1]
    title = render.cluster_label_rect(frame, scene.style)
    gap = render.PORT_GAP
    low, high = title.bottom + gap / 2, frame.y + frame.height - gap / 2
    assert start.y < low and end.y == low, (start, end, low)
    assert end.y < (low + high) / 2
    mcp = next(link for link in scene.links if link.label == "MCP")
    assert mcp.source_frame is not None and mcp.source_frame.label == "MCP clients"
    assert _on_border(render._route_for(mcp, scene).corners[0], mcp.source_frame) == "right"


def test_the_editor_meets_the_border_by_the_same_rule() -> None:
    runtime = runtime_script()
    for marker in (
        "const frameEnd",
        "frameEnd(edge.sourceFrame, other)",
        "frameEnd(edge.targetFrame, card)",
        # met at the point of the side nearest the other end's line
        "if (!node.frameId) return;",
        # a frame's wire goes back to the document as the frame's
        "edge.targetFrame && boundaryById(edge.targetFrame)",
        # dropped on a card, the end is that card's again
        "delete edge[end === 'target' ? 'targetFrame' : 'sourceFrame'];",
    ):
        assert marker in runtime, marker
