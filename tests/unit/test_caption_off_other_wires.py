"""A caption keeps off the other wires, and the checker says when one does not.

In the AI platform example a vertical wire ran straight through the "app +
API" caption and the checker still reported "no collisions": only a numbered
caption was kept off the other wires. Every caption now is (captions.py
``on_a_wire``; the runtime's ``chipCrossesWire``): it slides along its wire,
or to another stretch of it, to a spot no other wire runs through. The
picture checker reports a caption another wire crosses; one set on its own
wire, breaking the line it names, is that wire's and passes.
"""

from __future__ import annotations

import importlib.util
import math
import re
from pathlib import Path

from infragram.builders import captions
from infragram.builders.architecture import load_theme
from infragram.builders.render import render_svg
from infragram.builders.routing import Point
from infragram.builders.scene import Node, Scene, Style
from infragram.editor.bundle import runtime_script

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())


def _checker():
    path = ROOT / "skills" / "infragram-azure" / "scripts" / "project_check.py"
    spec = importlib.util.spec_from_file_location("project_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _chip(spot: captions.Spot, label: str) -> tuple[float, float, float, float]:
    width = captions.caption_width(label)
    left = spot.x - 4 if spot.side == "vertical" else spot.x - width / 2
    return left, spot.y - captions.CAPTION_TALL / 2 - 4, width, captions.CAPTION_TALL


def test_a_plain_caption_steps_off_a_wire_that_crosses_its_spot() -> None:
    own = [Point(0, 200), Point(400, 200)]
    # another wire straight up through the middle of this one, where the
    # caption would sit
    other = [Point(200, 0), Point(200, 400)]
    placer = captions.Placer([], grid=4, wires=[own, other])
    label = "app + API"
    spot = placer.place(label, own[0], own[-1], "right", own, "solid", None, None)
    assert not captions.crosses(_chip(spot, label), other), spot
    # and it still names its own wire
    left, top, width, tall = _chip(spot, label)
    assert top + tall <= 200 + captions.REACH and abs(spot.y - 188) <= captions.BESIDE


def test_a_lone_caption_keeps_its_place() -> None:
    own = [Point(0, 200), Point(400, 200)]
    placer = captions.Placer([], grid=4, wires=[own])
    spot = placer.place("app + API", own[0], own[-1], "right", own, "solid", None, None)
    assert (spot.x, spot.y) == (200, 188)


def _scene() -> Scene:
    scene = Scene(slug="captions", theme=load_theme("azure"), title="T", desc="", style=Style())
    cards = {
        name: Node(name=name, ref=name, x=x, y=y, width=208, height=64)
        for name, x, y in (("a", 0, 0), ("b", 600, 0), ("c", 1200, 300), ("d", 1200, 700))
    }
    scene.root.children.extend(cards.values())
    scene.link(cards["a"], cards["b"], label="alpha")
    scene.link(cards["c"], cards["d"], label="beta")
    scene.width, scene.height = 1600, 1000
    return scene


def _moved_caption(svg: str, label: str, x: float, y: float) -> str:
    """The picture with ``label``'s chip and text moved so the chip's middle
    sits at (x, y)."""
    text = re.search(rf'<text x="[^"]*" y="[^"]*"([^>]*)>{label}</text>', svg)
    chip = re.search(
        r'<rect x="([^"]*)" y="([^"]*)" width="([^"]*)" height="([^"]*)" rx="3"[^>]*/>\s*'
        + re.escape(text.group(0)),
        svg,
    )
    width, height = float(chip.group(3)), float(chip.group(4))
    left, top = x - width / 2, y - height / 2
    moved = (
        f'<rect x="{left:g}" y="{top:g}" width="{width:g}" height="{height:g}" rx="3"'
        + chip.group(0)[chip.group(0).index(' rx="3"') + len(' rx="3"') : chip.group(0).index("/>")]
        + "/>\n        "
        + f'<text x="{x:g}" y="{top + height / 2 + 4:g}"{text.group(1)}>{label}</text>'
    )
    return svg.replace(chip.group(0), moved)


def _wire_points(svg: str) -> list[list[tuple[float, float]]]:
    picture = _checker().read_picture(svg)
    return [edge["points"] for edge in picture.edges]


def test_the_checker_reports_a_caption_another_wire_crosses() -> None:
    svg = render_svg(_scene())
    beta = next(points for points in _wire_points(svg) if points[0][1] != points[-1][1])
    x = beta[0][0]
    y = (beta[0][1] + beta[-1][1]) / 2
    errors: list[str] = []
    _checker().check_svg(_moved_caption(svg, "alpha", x, y), errors)
    assert any("is crossed by connector edge-2" in error for error in errors), errors


def test_the_checker_accepts_a_caption_set_on_its_own_wire() -> None:
    svg = render_svg(_scene())
    clean: list[str] = []
    _checker().check_svg(svg, clean)
    assert not [error for error in clean if "is crossed by" in error], clean
    alpha = next(points for points in _wire_points(svg) if points[0][1] == points[-1][1])
    errors: list[str] = []
    x = (alpha[0][0] + alpha[-1][0]) / 2
    _checker().check_svg(_moved_caption(svg, "alpha", x, alpha[0][1]), errors)
    assert not [error for error in errors if "is crossed by" in error], errors


def test_the_editor_keeps_every_caption_off_the_other_wires() -> None:
    runtime = runtime_script()
    assert "if (!captionLead(item.edge) || !collectingCaptions) return false;" not in runtime
    body = runtime[runtime.index("const chipCrossesWire") : runtime.index("const sharesRun")]
    # off every other wire, kept captionKeep off on the first pass; a
    # numbered chip off its own wire too
    # keptBox takes the own wire since 2026-11-28: the other wires keep farther
    # off the chip than its own wire does, by caption.own_margin
    assert "captionWires.filter" in body and "keptBox(box, captionCorners(item))" in body
    assert "captionLead(item.edge)) && captionWires.some" in body
    best = runtime[
        runtime.index("const bestAutomaticLabel") : runtime.index("const resolvedEdgeLabel")
    ]
    assert "const nearer = strict =>" in best and "nearer(true)" in best and "nearer(false)" in best
    # every straight run of the wire, either side, a few gaps off (beside_runs)
    assert "const besideRuns" in runtime and "besideRuns(item, corners, 8)" in best
    # every run again, finer, before a wire goes through the chip (scan_runs)
    assert "const scanRuns" in runtime and "scanRuns(item, corners, 4)" in best
    # first with the other wires kept WIRE_KEEP off, then only kept out
    assert "captionKeep = WIRE_KEEP;" in best and "strictPass()" in best
    assert re.search(r"const WIRE_KEEP = (\d+);", runtime).group(1) == f"{captions.WIRE_KEEP:g}"
    assert re.search(r"const SCAN_STEP = (\d+);", runtime).group(1) == f"{captions.SCAN_STEP:g}"


def test_a_caption_finds_a_run_away_from_the_middle() -> None:
    """Wires through the whole middle of a dog-leg: the caption goes beside
    another of its runs, clear of all of them, and still names its wire."""
    own = [Point(0, 200), Point(300, 200), Point(300, 500), Point(600, 500)]
    others = [[Point(x, 100), Point(x, 600)] for x in range(120, 480, 24)]
    placer = captions.Placer([], grid=4, wires=[own, *others])
    label = "egress"
    spot = placer.place(label, own[0], own[-1], "right", own, "solid", None, None)
    chip = _chip(spot, label)
    assert not any(captions.crosses(chip, wire) for wire in others), spot
    left, top, width, tall = chip
    near = min(
        math.hypot(
            max(left - max(a.x, b.x), 0, min(a.x, b.x) - (left + width)),
            max(top - max(a.y, b.y), 0, min(a.y, b.y) - (top + tall)),
        )
        for a, b in zip(own, own[1:], strict=False)
    )
    assert near <= captions.REACH


def _reach(chip: tuple[float, float, float, float], wire: list[Point]) -> float:
    left, top, width, tall = chip
    return min(
        math.hypot(
            max(left - max(a.x, b.x), 0, min(a.x, b.x) - (left + width)),
            max(top - max(a.y, b.y), 0, min(a.y, b.y) - (top + tall)),
        )
        for a, b in zip(wire, wire[1:], strict=False)
    )


def test_a_caption_finds_the_one_clear_stretch_between_a_bundle_of_wires() -> None:
    """Wires up through the whole of a level wire but one stretch, which
    none of the fixed points along the wire falls in: the finer look along
    every run (scan_runs) finds it, where the caption used to sit on a wire."""
    own = [Point(0, 200), Point(600, 200)]
    others = [[Point(x, 100), Point(x, 300)] for x in range(20, 600, 20) if not 400 < x < 460]
    placer = captions.Placer([], grid=4, wires=[own, *others])
    label = "egress"
    spot = placer.place(label, own[0], own[-1], "right", own, "solid", None, None)
    chip = _chip(spot, label)
    assert not any(captions.crosses(chip, wire) for wire in others), spot
    assert _reach(chip, own) <= captions.REACH


def test_a_caption_keeps_off_a_wire_that_runs_along_it() -> None:
    """Another wire running along the caption's spot, nearer the chip than
    the caption's own wire, makes the caption read as that wire's: the
    caption takes a spot the other wire keeps WIRE_KEEP off, where there is one."""
    own = [Point(0, 200), Point(400, 200)]
    # level, 3 px above where the chip's top stands over the middle
    above = 188 - captions.CAPTION_TALL / 2 - 4 - 3
    other = [Point(120, above), Point(280, above)]
    placer = captions.Placer([], grid=4, wires=[own, other])
    label = "app + API"
    spot = placer.place(label, own[0], own[-1], "right", own, "solid", None, None)
    chip = _chip(spot, label)
    assert _reach(chip, other) >= captions.WIRE_KEEP - 1, (spot, chip)
    assert _reach(chip, own) <= captions.REACH
