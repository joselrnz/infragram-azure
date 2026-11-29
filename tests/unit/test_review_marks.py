"""A system-design review's marks on the picture.

The system-design plugin's views tag every box with its quadrant of the 2x2
(Infra HLD, Infra LLD, App HLD, App LLD) and mark what a review found
(present, partial, risk, spof, missing, unknown, n/a); a tier the flows need
that nobody built is a dashed gap box, a person a stadium, and a system
outside the one drawn a double-bordered box. These tests hold that both
renderers draw them from ``render-metrics.json`` ``review``, in plain text,
and that the legend says what each mark used means.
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


def _project(display: str = "card"):
    reset_ids()
    with Diagram(
        "Review",
        "Marks a review put on the picture.",
        slug="review",
        display=display,
        legend=[("status:partial", "half done")],
    ) as diagram:
        api = compute.VirtualMachine("API", "two instances").quadrant("app hld").status("present")
        api.attributes["editor_display_mode"] = display
        db = databases.GenericDatabase("DB", "one node").quadrant("Infra HLD").status("spof")
        limit = Box("Rate limit", "per key").quadrant("Infra HLD").gap()
        person = Box("Customer").shape("stadium").quadrant("App HLD")
        other = Box("Payments").shape("external").status("partial")
        person >> Edge("HTTPS") >> limit >> Edge("HTTPS") >> api >> Edge("SQL") >> db
        api >> Edge("authorize") >> other
    return diagram.to_project()


def _node(svg: str, name: str) -> str:
    match = re.search(rf'<g [^>]*data-node="{name}"[^>]*>.*?\n        </g>', svg, re.S)
    assert match, name
    return match.group(0)


def test_marks_are_attributes_checked_when_written() -> None:
    reset_ids()
    card = compute.VirtualMachine("App").quadrant("infra-lld").status("Partial")
    assert card.attributes["quadrant"] == "Infra LLD"
    assert card.attributes["tags"]["quadrant"] == "Infra LLD", "a tag, so --view finds it"
    assert card.attributes["status"] == "partial"
    gap = Box("Cache").gap()
    assert gap.attributes["gap"] is True and gap.attributes["status"] == "missing"
    with pytest.raises(ValueError, match="status is one of"):
        compute.VirtualMachine("App").status("great")
    with pytest.raises(ValueError, match="quadrant is one of"):
        compute.VirtualMachine("App").quadrant("Infra MLD")
    with pytest.raises(ValueError, match="shape is one of"):
        Box("X").shape("circle")
    assert {"stadium", "external"} <= set(panels.SHAPES)


def test_a_card_says_its_quadrant_and_status_in_its_corner() -> None:
    svg = render_project_svg(_project())
    review = metrics.review()
    api = _node(svg, "api")
    status = re.search(r'<text data-review-status="present"[^>]*>Present</text>', api)
    quadrant = re.search(r'<text data-review-quadrant="App HLD"[^>]*>App HLD</text>', api)
    assert status and quadrant
    assert f'fill="{review.marks["present"].ink}"' in status.group(0)
    # read right to left: the status nearest the corner, the tag left of it
    x = lambda m: float(re.search(r' x="([\d.]+)"', m.group(0)).group(1))  # noqa: E731
    assert x(quadrant) < x(status)
    assert ">SPOF</t" in _node(svg, "db"), "a glyph or a card: the word is drawn"


def test_a_gap_is_a_dashed_unfilled_box() -> None:
    svg = render_project_svg(_project())
    gap = _node(svg, "rate-limit")
    review = metrics.review()
    outline = re.search(r"<[^>]*data-gap[^>]*>", gap)
    assert outline and f'stroke-dasharray="{review.gap_dash}"' in outline.group(0)
    assert 'fill="none"' in gap
    assert 'data-review-status="missing"' in gap


def test_a_panel_gives_its_marks_a_line_of_their_own() -> None:
    plain = panels.panel_of({"shape": "stadium"}, "")
    marked = panels.panel_of({"shape": "stadium", "quadrant": "App HLD"}, "")
    assert (
        panels.heading_height(marked) == panels.heading_height(plain) + metrics.panel().detail_line
    )
    svg = render_project_svg(_project())
    customer = _node(svg, "customer")
    assert re.search(r'<rect [^>]*rx="(\d+(\.\d+)?)"', customer)
    assert 'data-review-quadrant="App HLD"' in customer
    payments = _node(svg, "payments")
    # an external system: a second border just inside the first
    assert len(re.findall(r'<rect [^>]*fill="none" stroke="[^"]+" stroke-width', payments)) >= 2


def test_a_bare_glyph_is_taller_for_its_marks() -> None:
    svg = render_project_svg(_project(display="icon"))
    heights = {
        name: float(re.search(r'<rect [^>]*height="([\d.]+)"', _node(svg, name)).group(1))
        for name in ("api",)
    }
    assert heights["api"] == metrics.icon_node()["height"] + metrics.review().icon_line
    assert 'data-review-status="present"' in _node(svg, "api")


def test_the_legend_says_what_each_mark_used_means() -> None:
    svg = render_project_svg(_project())
    legend = svg[svg.index("data-legend-strip") :]
    assert 'data-legend-status="present"' in legend and 'data-legend-status="spof"' in legend
    assert "half done" in legend, "the diagram's own words win"
    assert "data-legend-gap" in legend
    assert 'data-legend-status="risk"' not in legend, "only the marks used"


def test_the_editor_draws_the_same_marks() -> None:
    html = render_project_html(_project())
    state = json.loads(
        re.search(r'id="infragram-editor-state"[^>]*>(.*?)</script>', html, re.S).group(1)
    )
    nodes = {node["name"]: node for node in state["nodes"]}
    assert nodes["API"]["attributes"]["status"] == "present"
    assert nodes["Rate limit"]["attributes"]["gap"] is True
    shapes = (RUNTIME / "14-shapes.js").read_text(encoding="utf-8")
    assert "METRICS.review" in shapes and "data-review-${role}" in shapes
    assert "'stadium', 'external'" in shapes
    legend = (RUNTIME / "15-overlays.js").read_text(encoding="utf-8")
    assert "type: 'status'" in legend and "type: 'gap'" in legend


def test_the_review_example_marks_every_card() -> None:
    namespace = runpy.run_path(str(ROOT / "examples" / "system_design_review.py"))
    svg = render_project_svg(namespace["diagram"].to_project())
    assert svg.count("data-review-quadrant=") == 12
    assert {"present", "partial", "spof", "missing", "unknown"} <= set(
        re.findall(r'data-review-status="([^"]+)"', svg)
    )
