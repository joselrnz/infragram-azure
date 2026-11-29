"""The house crossing, a gap, drawn the same in the editor, its SVG and
draw.io exports and the static picture."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from infragram.exports import render_project_html, render_project_svg, render_timeout_ms
from infragram.projects import CloudProject

pytestmark = pytest.mark.skipif(
    os.environ.get("INFRAGRAM_RUN_BROWSER_TESTS") != "1",
    reason="set INFRAGRAM_RUN_BROWSER_TESTS=1 to run Chromium editor checks",
)


def crossing_project(display: str = "card", crossings: str = "plain") -> CloudProject:
    nodes = []
    for name, x, y, target, ports, kind in [
        ("app", 100, 350, "firewall", ("right", "left"), "solid"),
        ("firewall", 900, 350, None, (), "solid"),
        ("dns", 500, 80, "resolver", ("bottom", "top"), "dotted"),
        ("resolver", 500, 700, None, (), "dotted"),
    ]:
        attributes = {"editor_x": x, "editor_y": y, "editor_display_mode": display}
        if target:
            attributes["editor_edge_styles"] = {
                target: {
                    "source_port": ports[0],
                    "target_port": ports[1],
                }
            }
        nodes.append(
            {
                "id": name,
                "name": name.title(),
                "type": "service",
                "attributes": attributes,
                "connections": [{"target": target, "kind": kind}] if target else [],
            }
        )
    return CloudProject.model_validate(
        {
            "slug": "crossing-bridges",
            "title": "Crossing bridges",
            "description": "Independent paths.",
            "kind": "single-cloud",
            "providers": [{"id": "azure"}],
            "presentation": {"size": "fit", "display": display, "crossings": crossings},
            "topology": {
                "id": "root",
                "name": "Crossing bridges",
                "type": "group",
                "children": nodes,
            },
        }
    )


def test_a_gap_breaks_the_later_wire_in_the_editor_as_in_the_static_picture(
    tmp_path: Path,
) -> None:
    """The house crossing: the wire drawn later (dns to resolver) breaks
    either side of the earlier one, in the page, in its SVG export and in
    the static picture, with the same rectangle."""
    sync_api = pytest.importorskip("playwright.sync_api")
    project = crossing_project(crossings="gap")
    source = tmp_path / "gap.html"
    source.write_text(render_project_html(project), encoding="utf-8")
    with sync_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1500, "height": 1000})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(source.as_uri() + "?fresh=gaps")
            page.wait_for_function("window.infragramEditor", timeout=render_timeout_ms())
            assert page.locator('[data-crossings="gap"]').get_attribute("aria-pressed") == "true"
            later = page.locator('[data-graph-edge][data-crossing-count="1"]')
            assert later.count() == 1
            assert later.get_attribute("data-edge-id") == page.evaluate(
                "() => window.infragramEditor.getState().edges[1].id"
            )
            rect = page.locator("[data-crossing-mask] rect[fill='#000']")
            assert rect.count() == 1
            editor_rect = [
                float(rect.get_attribute(name)) for name in ("x", "y", "width", "height")
            ]
            picture = page.evaluate("() => window.infragramEditor.exportSvg()")
            assert 'data-crossing-count="1"' in picture and "<mask" in picture
            # draw.io draws the same: a gap jump on every wire, rounded bends
            drawing = page.evaluate("window.infragramEditor.exportDrawio()")
            assert "jumpStyle=gap;" in drawing and "rounded=1;arcSize=12;" in drawing
            assert not errors, errors
        finally:
            browser.close()
    static = render_project_svg(project)
    found = re.search(
        r'<rect x="([-\d.]+)" y="([-\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="#000"/>',
        static,
    )
    assert found, "the static picture draws the gap too"
    assert [float(value) for value in found.groups()] == pytest.approx(editor_rect, abs=0.01)
