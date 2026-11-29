"""Compact cloud pages and an optional offline 3D builder from the same Azure edition."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

from infragram.editor.shell import (
    LIBRARY_ENCODING,
    library_catalog_from_html,
    page_carries_3d_renderer,
)
from infragram.exports import render_project_html
from infragram.projects import CloudProject

TEMPLATES = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "infragram-azure"
    / "assets"
    / "templates"
    / "cloud"
)


def _template(name: str) -> CloudProject:
    return CloudProject.load(TEMPLATES / f"{name}.infragram.json")


def test_the_library_payload_travels_deflated_and_reads_back() -> None:
    html = render_project_html(_template("azure-api"))
    assert f'id="infragram-library-catalog" data-encoding="{LIBRARY_ENCODING}"' in html
    library = library_catalog_from_html(html)
    assert library["selectedProviders"] == ["azure"]
    assert any(component["provider"] == "azure" for component in library["components"])
    assert "DecompressionStream" in html, "the page inflates it itself"


def test_a_cloud_page_leaves_the_optional_3d_renderer_out() -> None:
    project = _template("azure-api")
    assert page_carries_3d_renderer(project, "project") is False
    html = render_project_html(project)
    assert "/* no 3D renderer" in html and "THREE" not in html
    assert "data-iso-unavailable" in html


def test_all_libraries_embeds_the_3d_builder_and_renderer_offline() -> None:
    project = _template("azure-api")
    assert page_carries_3d_renderer(project, "all") is True
    html = render_project_html(project, libraries="all")
    assert "THREE" in html and "data-infragram-iso3d" in html
    assert "data-iso-builder" in html and 'id="infragram-iso3d-vocabulary"' in html
    assert tuple(provider["id"] for provider in library_catalog_from_html(html)["providers"]) == (
        "azure",
        "kubernetes",
        "databricks",
    )

    class Scripts(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "script":
                assert "src" not in dict(attrs), "the builder must carry its runtime offline"

    Scripts().feed(html)
    # The plainer picture (caption halos and grounds, untabbed groups, frame
    # titles that read, the dark-parts filter and its table, cards sized to
    # their text) took this page just past 4.65 MB, and the download menu's
    # Theme, Display and Size rows with their presets to 4.67 MB. Wires drawn
    # to read zoomed in (2026-11-28: gapPlan, easeJogs, the reworked
    # spreadWires and keptBox, and their metrics) took it to 4.704 MB. A
    # system-design review's marks on the cards (status, quadrant, gap card,
    # person and external shapes) and their legend took it to 4.714 MB.
    # The rest of the system-design work (replica counts, deployment lines,
    # evidence footnotes, layer bands and the 2x2 in the runtime, and 34 more
    # shared primitives in the sidebar) took it to 4.724 MB.
    assert len(html.encode("utf-8")) < 4_730_000


def test_exported_pages_stay_small() -> None:
    """Catch an uncompressed catalog or a needless 1.6 MB renderer, while
    allowing the shared editor's costs, views, policy and export controls,
    the right-click menu's icons, view entries and More actions (about
    17 KB), and opening a frame alone, the refresh lens and comments (about
    33 KB). The title block every export carries above the drawing (its
    layout in the runtime, the download menu's Include title and the static
    picture's own block) adds about 9 KB, taking azure-api just past
    2.71 MB. Wires that share a side each meeting it at their own point, a
    wire aimed at a frame meeting its border and every caption kept off the
    other wires (the runtime, and the caption ids the static picture now
    carries) add about 12 KB, taking it past 2.73 MB. The plainer picture
    (caption halos and the ground they take, untabbed groups, frame titles
    that read, the dark-parts filter and its table, cards sized to their
    text, steps lifted on the dark canvas) adds about 11 KB, taking it past
    2.74 MB. The download menu's Theme, Display and Size rows, its scale
    with the pixel size and the size presets add about 15 KB, taking it past
    2.75 MB. Brand marks lifted on the dark canvas, components drawn faint
    when not serving, panel meters and like rows laid out as a table add
    about 15 KB, taking it past 2.77 MB. Wires drawn to read zoomed in
    (2026-11-28): the gap at a crossing, a jog eased off its card, a bundle
    laid a full step apart, a caption kept nearer its own wire (gapPlan,
    easeJogs, bordersCrossed, the reworked spreadWires and keptBox), the
    metrics that explain them, and a paper tab painted the ground of its
    tinted frame add about 17 KB, taking azure-api past 2.788 MB and
    azure-web-app-front-door past 2.975 MB. The system-design work (review
    marks, replica counts, deployment lines, evidence footnotes, layer
    bands and the 2x2 in the runtime, 34 more shared primitives in the
    sidebar) adds about 21 KB, taking azure-api past 2.808 MB and
    azure-web-app-front-door past 2.996 MB."""
    sizes = {
        name: len(render_project_html(_template(name)).encode("utf-8"))
        for name in ("azure-api", "azure-web-app-front-door")
    }
    assert sizes["azure-api"] < 2_815_000, sizes
    assert sizes["azure-web-app-front-door"] < 3_005_000, sizes
