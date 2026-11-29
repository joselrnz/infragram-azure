"""One export can draw its crossings another way: ``--crossings`` and MCP's ``crossings``.

A diagram says how its unconnected wires cross (``presentation.crossings``:
a gap, a bridge or nothing). The command line's ``compose``,
``export:project`` and ``export:set`` take ``--crossings gap|bridge|plain``
and the MCP tools that export take ``crossings`` in their ``export``
options, to draw that one export another way without changing the diagram.
An unknown style is refused with the ones there are.
"""

from __future__ import annotations

import io
import json
import re
from contextlib import redirect_stderr
from typing import get_args

import pytest

from infragram import compose
from infragram.cli.user import compose as compose_command, export_project, export_set, options
from infragram.exports import ExportResult
from infragram.mcp import TOOLS, handle
from infragram.paths import skill_assets
from infragram.projects import CloudProject
from infragram.projects.parts import Presentation

TEMPLATE = skill_assets() / "templates" / "cloud" / "azure-hub-spoke-landing-zone.infragram.json"


@pytest.fixture
def recorded(monkeypatch) -> list[CloudProject]:
    """The project each export was handed, in place of drawing it."""
    calls: list[CloudProject] = []

    def fake_export_project(project, output_dir, **keywords):
        calls.append(project)
        output_dir.mkdir(parents=True, exist_ok=True)
        page = output_dir / f"{project.slug}.html"
        page.write_text("<html></html>", encoding="utf-8")
        return ExportResult(html=page)

    monkeypatch.setattr(compose.document, "export_project", fake_export_project)
    return calls


def test_the_choices_are_the_documents_own() -> None:
    assert set(options.CROSSINGS) == set(
        get_args(Presentation.model_fields["crossings"].annotation)
    )


@pytest.mark.parametrize("style", ["gap", "bridge", "plain"])
def test_export_project_draws_the_crossings_asked_for(recorded, tmp_path, style: str) -> None:
    args = [str(TEMPLATE), "--formats", "html", "--output-dir", str(tmp_path)]
    assert export_project.main([*args, "--crossings", style]) == 0
    assert recorded[-1].presentation.crossings == style


def test_without_the_option_the_document_keeps_its_own(recorded, tmp_path) -> None:
    document = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    document["presentation"]["crossings"] = "bridge"
    source = tmp_path / "bridged.infragram.json"
    source.write_text(json.dumps(document), encoding="utf-8")
    out = tmp_path / "out"
    assert export_project.main([str(source), "--formats", "html", "--output-dir", str(out)]) == 0
    assert recorded[-1].presentation.crossings == "bridge"
    assert (
        export_project.main(
            [str(source), "--formats", "html", "--output-dir", str(out), "--force"]
            + ["--crossings", "plain"]
        )
        == 0
    )
    assert recorded[-1].presentation.crossings == "plain"
    assert json.loads(source.read_text(encoding="utf-8"))["presentation"]["crossings"] == "bridge"


def test_compose_and_export_set_take_it_too(recorded, tmp_path) -> None:
    spec = tmp_path / "net.py"
    spec.write_text(
        "from infragram.author import Diagram\n"
        "from infragram.nodes.azure import compute\n"
        "with Diagram('Net', slug='net') as diagram:\n"
        "    compute.VirtualMachine('web')\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    assert (
        compose_command.main(
            [str(spec), "--formats", "html", "--output-dir", str(out), "--crossings", "bridge"]
        )
        == 0
    )
    assert recorded[-1].presentation.crossings == "bridge"
    folder = tmp_path / "set"
    folder.mkdir()
    (folder / "hub.infragram.json").write_bytes(TEMPLATE.read_bytes())
    assert (
        export_set.main([str(folder), "--formats", "html", "--passes", "0", "--crossings", "plain"])
        == 0
    )
    assert recorded[-1].presentation.crossings == "plain"
    readme = (folder / "README.md").read_text(encoding="utf-8")
    assert "--crossings plain" in readme, "the rebuild command keeps it"


def test_an_unknown_style_is_refused_with_the_ones_there_are(tmp_path) -> None:
    error = io.StringIO()
    with redirect_stderr(error), pytest.raises(SystemExit) as stopped:
        export_project.build_parser().parse_args([str(TEMPLATE), "--crossings", "hop"])
    assert stopped.value.code == 2
    said = error.getvalue()
    assert "invalid choice: 'hop'" in said
    assert re.search(r"choose from '?gap'?, '?bridge'?, '?plain'?", said), said


def _call(tool: str, arguments: dict) -> dict:
    return handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
    )["result"]


@pytest.mark.parametrize("tool", ["compose", "export_project", "export_set"])
def test_every_exporting_tool_offers_it(tool: str) -> None:
    found = next(item for item in TOOLS if item.name == tool)
    assert found.export_options["crossings"]["enum"] == list(options.CROSSINGS)
    listing = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
    described = next(item for item in listing if item["name"] == tool)
    export = described["inputSchema"]["properties"]["export"]
    assert (
        "crossings" in export["properties"]
        and "crossings (gap, bridge or plain" in export["description"]
    )


def test_mcp_passes_it_to_the_command() -> None:
    from infragram.mcp.run import _arguments

    compose_tool = next(item for item in TOOLS if item.name == "compose")
    arguments = _arguments(compose_tool, {"spec": "a.py", "export": {"crossings": "bridge"}})
    assert arguments == {"spec": "a.py", "crossings": "bridge"}
    argv = compose_tool.argv(arguments)
    assert argv[argv.index("--crossings") + 1] == "bridge"


def test_mcp_refuses_an_unknown_style_with_the_ones_there_are() -> None:
    answer = _call("compose", {"spec": "a.py", "export": {"crossings": "hop"}})
    assert answer["isError"]
    text = answer["content"][0]["text"]
    assert all(re.search(rf"\b{style}\b", text) for style in options.CROSSINGS), text


def test_a_bridge_lands_on_no_bend_arrowhead_or_caption() -> None:
    """With the 1.5 px wires and 6 px rounded bends, every hop of the busiest
    shipped template keeps off a rounded bend (its own wire's or the wire it
    crosses), off either end of a wire, where an arrowhead sits, and out of
    every caption's box."""
    from infragram.builders import arrowheads, metrics
    from infragram.exports import render_project_svg

    project = CloudProject.load(TEMPLATE)
    project = project.model_copy(
        update={"presentation": project.presentation.model_copy(update={"crossings": "bridge"})}
    )
    svg = render_project_svg(project)
    paths = re.findall(r'<path d="(M[^"]*)" fill="none" stroke="[^"]+" stroke-width', svg)
    radius = metrics.load().router.crossing_radius
    number = r"(-?[\d.]+)"
    bends, ends, hops = [], [], []
    for d in paths:
        for x, y in re.findall(rf"Q{number},{number}", d):
            bends.append((float(x), float(y)))
        points = re.findall(rf"[ML]{number},{number}", d)
        ends += [tuple(map(float, points[0]))] if points else []
        last = re.findall(rf"{number},{number}\s*$", d.strip())
        ends += [tuple(map(float, last[-1]))] if last else []
        # a hop: a line to one foot, then a half circle to the other
        hop = rf"L{number},{number} A{number},{number} 0 0 [01] {number},{number}"
        for x0, y, _rx, _ry, x1, _y1 in re.findall(hop, d):
            hops.append(((float(x0) + float(x1)) / 2, float(y)))
    assert len(hops) >= 10, "the template crosses its wires often enough to show bridges"
    captions = [
        tuple(map(float, box))
        for box in re.findall(
            rf'<rect x="{number}" y="{number}" width="{number}" height="{number}" rx="3" '
            'fill="none" stroke="none"/>',
            svg,
        )
    ]
    assert captions
    for x, y in hops:
        assert all(abs(x - bx) + abs(y - by) > radius + 2 for bx, by in bends), (x, y)
        assert all(abs(x - ex) + abs(y - ey) > radius + arrowheads.shaft() for ex, ey in ends)
        for cx, cy, width, height in captions:
            inside_x = cx - radius < x < cx + width + radius
            inside_y = cy - radius < y < cy + height + radius
            assert not (inside_x and inside_y), f"a hop at {x},{y} enters a caption"
