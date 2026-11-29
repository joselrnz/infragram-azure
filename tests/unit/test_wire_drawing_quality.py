"""A wire reads as a wire when the picture is zoomed in.

The owner zoomed in on exports and found arrowheads so small most arrows
read as plain lines, wires crossing with nothing to say which way each goes,
wires the same weight as a frame's border, parallel wires 7 px apart, short
zig-zags just before a card, and every bend a hard square elbow. Each fix is
a number in ``render-metrics.json`` or ``arrowheads.json`` and a rule both
renderers follow; these tests hold the numbers and the rules, and that the
editor runtime follows each rule the way the Python renderer does.
"""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from infragram.builders import arrowheads, metrics
from infragram.builders.crossings import crossing_plan
from infragram.builders.routing import Point, Rect, Route, ease_jogs, spread
from infragram.editor.bundle import RUNTIME

ROUTER = metrics.router()


def _wire(*points: tuple[float, float]) -> list[Point]:
    return [Point(x, y) for x, y in points]


# -- 1. Arrowheads -----------------------------------------------------------


def test_the_house_head_is_a_clear_filled_head_sized_to_the_wire() -> None:
    head = arrowheads.head("triangle")
    widths = metrics.link_widths()
    # about 8 px long at 1x, the size AWS's own pictures draw a head beside a
    # 1.5 px wire, and wider than the wire four times over
    assert head.length >= 8 and head.width >= 7
    assert head.width >= 4 * max(widths.values())
    assert 'fill="{paint}"' in head.markup
    # the straight wire kept under the head is longer than the head, so a
    # rounded bend never runs into it
    assert arrowheads.shaft() >= head.length + 4


def test_the_tip_sits_on_the_anchor_and_the_wire_stops_under_the_head() -> None:
    head = arrowheads.head("triangle")
    clear = arrowheads.tip_clear()
    marker = head.marker("m", "#000", clear)
    # the wire stops ``clear`` short of the anchor and refX carries the tip
    # back by as much, so the tip touches the card's edge, no gap, no overlap
    assert f'refX="{head.length - clear:g}"' in marker
    # where the wire stops the head is still wider than the wire, so no
    # stroke pokes out of the point
    widest = max(metrics.link_widths().values())
    assert head.width * clear / head.length >= widest


# -- 2. Crossings -------------------------------------------------------------


def test_a_crossing_breaks_the_later_wire_either_side_of_the_earlier_one() -> None:
    gap = ROUTER["crossing_gap"]
    paths, masks, counts = crossing_plan(
        [("M150,20 V260", 1.5), ("M20,100 H280", 1.5)], style="gap"
    )
    assert paths == ["M150,20 V260", "M20,100 H280"], "a gap changes no path"
    assert counts == {1: 1} and set(masks) == {1}, "the wire drawn later breaks"
    ((x, y, width, height),) = masks[1]
    # the gap runs ``crossing_gap`` px clear either side of the other stroke
    assert x == 150 - (0.75 + gap) and width == 2 * (0.75 + gap)
    assert y < 100 - 0.75 and y + height > 100 + 0.75


def test_the_same_wire_breaks_whichever_way_the_two_run() -> None:
    _, masks, _ = crossing_plan([("M20,100 H280", 1.5), ("M150,20 V260", 1.5)], style="gap")
    assert set(masks) == {1}, "the later wire, here the upright one"


@pytest.mark.parametrize(
    "other",
    [
        "M150,100 V260",  # ends on the first wire: a junction
        "M150,20 V100",  # arrives at it from the other side
        "M20,100 H280",  # a shared run, not a crossing
    ],
)
def test_a_junction_or_a_shared_run_is_left_whole(other: str) -> None:
    paths, masks, counts = crossing_plan([("M20,100 H280", 1.5), (other, 1.5)], style="gap")
    assert not masks and not counts, other


def test_a_gap_clears_the_broken_wires_own_card_by_a_shaft() -> None:
    shaft = arrowheads.shaft()
    reach = 0.75 + ROUTER["crossing_gap"]
    # the upright wire is drawn later and ends 20 px below the level one
    near = f"M150,{100 + reach + shaft - 1:g} V20"
    far = f"M150,{100 + reach + shaft + 2:g} V20"
    assert not crossing_plan([("M20,100 H280", 1.5), (near, 1.5)], style="gap")[1]
    assert crossing_plan([("M20,100 H280", 1.5), (far, 1.5)], style="gap")[1]


# -- 3. A wire is not a frame's border ---------------------------------------


def test_a_wire_is_heavier_than_a_frame_and_broken_wires_are_not_dashed_frames() -> None:
    widths = metrics.link_widths()
    dashes = metrics.link_dashes()
    frame_width = metrics.load().frame.widths.get("cloud", 1.0)
    assert min(widths.values()) >= frame_width + 0.5
    # the frames' own patterns (render-metrics frame dashes)
    for frame_dash in ("5,4", "2,3", "5 4", "2 3"):
        assert dashes["dashed"].replace(",", " ") != frame_dash.replace(",", " ")
        assert dashes["dotted"].replace(",", " ") != frame_dash.replace(",", " ")


def test_the_wire_has_its_own_colour_on_every_canvas() -> None:
    from infragram.editor.tokens import PALETTE_SELECTORS, canvas_tokens
    from infragram.themes.colour import contrast

    for palette in PALETTE_SELECTORS:
        tokens = canvas_tokens(palette)
        wire = tokens["--wire-color"]
        # not the canvas's border grey, nor its text ink, and readable on the
        # ground as a graphic (3:1)
        assert wire.lower() not in {
            tokens["--border-color"].lower(),
            tokens["--text-canvas"].lower(),
        }
        assert (contrast(wire, tokens["--canvas-bg"]) or 0) >= 3, palette


# -- 4. Spacing ---------------------------------------------------------------


def _spread(wires, boxes=(), rails=()):
    return spread(
        wires,
        list(boxes),
        list(rails),
        gap=float(ROUTER["spread"]),
        least=float(ROUTER["spread_min"]),
        end=float(ROUTER["clearance"]),
        reach=float(ROUTER["margin"]),
        band=float(ROUTER["rail"]),
    )


def test_parallel_wires_in_open_room_are_a_full_step_apart() -> None:
    assert ROUTER["spread"] >= 12
    one = _wire((0, 200), (100, 200), (100, 0), (200, 0))
    two = _wire((0, 180), (104, 180), (104, 20), (200, 20))
    moved = _spread([one, two])
    xs = sorted(wire[1].x for wire in moved if wire)
    assert xs[1] - xs[0] == ROUTER["spread"], xs


def test_a_bundle_between_two_close_borders_moves_out_to_where_it_fits() -> None:
    # three wires climb between two frames' borders 24 px apart: no room for
    # three lanes a step off both, so the bundle goes past the right border
    wires = [
        _wire((0, 300 - 10 * n), (100, 300 - 10 * n), (100, 10 * n), (300, 10 * n))
        for n in range(3)
    ]
    rails = [("v", 88.0, -100.0, 400.0), ("v", 112.0, -100.0, 400.0)]
    moved = _spread(wires, rails=rails)
    xs = sorted(wire[1].x for wire in moved if wire)
    gap = ROUTER["spread"]
    assert all(b - a == gap for a, b in zip(xs, xs[1:], strict=False)), xs
    assert all(abs(x - line) >= gap for x in xs for _, line, _, _ in rails), xs


def test_a_lone_wire_keeps_a_step_off_a_border_it_runs_along() -> None:
    wire = _wire((0, 200), (100, 200), (100, 0), (200, 0))
    border = [("v", 106.0, -50.0, 250.0)]
    (moved,) = _spread([wire], rails=border)
    assert moved is not None
    assert abs(moved[1].x - 106.0) >= ROUTER["spread"]


# -- 5. Jogs ------------------------------------------------------------------


def test_a_jog_by_the_card_moves_away_from_it_clear_of_the_borders() -> None:
    # out of the card's top at y=700, 20 px up, 64 px left, up to y=594: the
    # sideways run sits by the card. Two frame borders cross the room at
    # y=650 and y=610; the run moves off the card, a stub or more, and keeps
    # a stub off both borders, nearest the middle of the Z on the 4 px grid.
    route = _wire((1712, 700), (1712, 680), (1648, 680), (1648, 594))
    rails = [("h", 650.0, 1500.0, 1900.0), ("h", 610.0, 1500.0, 1900.0)]
    stub = ROUTER["stub"]
    eased = ease_jogs(route, [], rails, jog=ROUTER["jog"], stub=stub, grid=ROUTER["grid"])
    run = eased[1].y
    assert eased[0] == route[0] and eased[-1] == route[-1]
    assert eased[1].y == eased[2].y
    assert 700 - run > 20 and min(abs(run - 650), abs(run - 610)) >= stub, run


def test_a_jog_never_moves_into_a_card() -> None:
    route = _wire((1712, 700), (1712, 680), (1648, 680), (1648, 594))
    card = Rect(1600, 600, 1760, 660)
    eased = ease_jogs(route, [card], [], jog=ROUTER["jog"], stub=ROUTER["stub"], grid=4)
    assert eased == route


# -- 7. Corners ---------------------------------------------------------------


def test_a_bend_is_rounded_and_never_wider_than_half_its_shorter_leg() -> None:
    radius = metrics.corner_radius(None)
    assert metrics.load().router.corners.default == "rounded"
    assert 4 <= radius <= 6
    path = Route(tuple(_wire((0, 0), (100, 0), (100, 6), (200, 6)))).to_path(radius)
    # a 6 px leg takes a bend of 3 at each end, not 6
    assert "Q100,0 100,3" in path and "Q100,6 103,6" in path


# -- The editor follows the same rules ----------------------------------------


def _slice(source: str, name: str) -> str:
    start = source.index(f"  const {name} = ")
    line = source[start : source.index("\n", start)]
    if line.rstrip().endswith(";"):
        return line
    return source[start : source.index("\n  };\n", start) + 5]


def _node(script: str, payload: object, folder) -> object:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is needed to run the editor's rules")
    # the page's metrics make the script longer than a command line holds
    path = folder / "rules.js"
    path.write_text(script, encoding="utf-8", newline="\n")
    result = subprocess.run(
        [node, str(path)], input=json.dumps(payload), capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


def test_the_editor_draws_gaps_eases_jogs_and_spreads_by_the_same_rules(tmp_path) -> None:
    routing = (RUNTIME / "12-routing.js").read_text(encoding="utf-8")
    pure = "\n".join(
        _slice(routing, name)
        for name in (
            "segmentBlocked",
            "railOverlap",
            "railRun",
            "crossingSegments",
            "gapPlan",
            "spreadWires",
            "bordersCrossed",
            "easeJogs",
            "tidyCorners",
        )
    )
    route = {
        "clearance": ROUTER["clearance"],
        "margin": ROUTER["margin"],
        "rail": ROUTER["rail"],
        "spread": ROUTER["spread"],
        "spreadMin": ROUTER["spread_min"],
        "stub": ROUTER["stub"],
    }
    gaps = [
        [["M150,20 V260", 1.5], ["M20,100 H280", 1.5]],
        [
            ["M20,100 H280", 1.5],
            ["M150,20 V260", 1.5],
            ["M20,200 L120,200 Q126,200 126,206 L126,300", 2],
        ],
    ]
    jog = {
        "route": [[1712, 700], [1712, 680], [1648, 680], [1648, 594]],
        "rails": [["h", 650.0, 1500.0, 1900.0], ["h", 610.0, 1500.0, 1900.0]],
    }
    bundle = {
        "wires": [
            [[0, 300 - 10 * n], [100, 300 - 10 * n], [100, 10 * n], [300, 10 * n]] for n in range(3)
        ],
        "rails": [["v", 88.0, -100.0, 400.0], ["v", 112.0, -100.0, 400.0]],
    }
    script = (
        f"const METRICS={json.dumps(metrics.spec())};\n"
        f"const ARROWHEADS={json.dumps(arrowheads.spec())};\n"
        f"const ROUTE={json.dumps(route)};\n"
        + pure
        + """
      let input=''; process.stdin.on('data',part=>input+=part);
      process.stdin.on('end',()=>{
        const data=JSON.parse(input);
        const rail=([axis,at,lo,hi])=>({axis,at,lo,hi});
        const pt=([x,y])=>({x,y});
        const gaps=data.gaps.map(wires=>{const plan=gapPlan(wires);
          return {masks:Object.fromEntries(plan.masks),counts:Object.fromEntries(plan.counts)};});
        const jog=easeJogs(data.jog.route.map(pt),[],data.jog.rails.map(rail)).map(p=>[p.x,p.y]);
        const spread=spreadWires(data.bundle.wires.map(w=>w.map(pt)),[],data.bundle.rails.map(rail))
          .map(w=>w.map(p=>[p.x,p.y]));
        process.stdout.write(JSON.stringify({gaps,jog,spread}));
      });
    """
    )
    found = _node(script, {"gaps": gaps, "jog": jog, "bundle": bundle}, tmp_path)
    expected_gaps = []
    for wires in gaps:
        _, masks, counts = crossing_plan([tuple(wire) for wire in wires], style="gap")
        expected_gaps.append(
            {
                "masks": {str(k): [list(m) for m in v] for k, v in masks.items()},
                "counts": {str(k): v for k, v in counts.items()},
            }
        )
    assert found["gaps"] == expected_gaps
    eased = ease_jogs(
        _wire(*jog["route"]),
        [],
        [tuple(r) for r in jog["rails"]],
        jog=ROUTER["jog"],
        stub=ROUTER["stub"],
        grid=ROUTER["grid"],
        band=ROUTER["rail"],
    )
    assert found["jog"] == [[p.x, p.y] for p in eased]
    spread_py = _spread(
        [_wire(*w) for w in bundle["wires"]], rails=[tuple(r) for r in bundle["rails"]]
    )
    assert found["spread"] == [[[p.x, p.y] for p in w] for w in spread_py if w]


def test_the_checker_names_a_crossing_with_no_gap() -> None:
    import re
    from pathlib import Path

    from infragram.cli.user.checker import checker
    from infragram.exports import render_project_svg
    from infragram.projects import CloudProject

    root = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())
    project = CloudProject.load(
        root
        / "skills/infragram-azure/assets/templates/cloud"
        / "azure-hub-spoke-landing-zone.infragram.json"
    )
    document = project.model_dump(mode="json")
    svg = render_project_svg(project)
    check = checker()
    errors: list[str] = []
    check.check_svg(svg, errors, document)
    assert not errors, errors
    assert check._crossing_gaps(svg), "the template has crossings to mark"
    unmasked = re.sub(r' mask="url\(#[^)]+\)"', "", svg)
    errors = []
    check.check_svg(unmasked, errors, document)
    assert any("with no gap" in error for error in errors), errors
