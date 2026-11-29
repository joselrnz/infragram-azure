"""Every exported picture carries its title and description above the drawing.

A PNG or SVG sent on its own used to arrive without its name: the title and
the description lived only on the HTML page. Both renderers now draw them
above the drawing (builders/title_block.py, the editor's titleBlockLayout)
from one set of numbers, a document can turn them off
(``presentation.title_block``, ``Diagram(title_block=False)``,
``--no-title``), and a size preset still holds its size.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from infragram.author import Diagram
from infragram.builders import metrics
from infragram.builders.title_block import lay_out, wrap
from infragram.cli.user import export_project, options
from infragram.editor.bundle import runtime_script
from infragram.exports import render_project_svg
from infragram.exports.framing import frame_svg
from infragram.exports.presets import SIZE_PRESETS
from infragram.exports.render import render_project_html
from infragram.exports.svg import extract_svg
from infragram.nodes.azure import compute, databases
from infragram.paths import skill_assets
from infragram.projects import CloudProject

TEMPLATES = skill_assets() / "templates" / "cloud"
SVG = "{http://www.w3.org/2000/svg}"
RUNTIME = runtime_script()


def _project(**presentation) -> CloudProject:
    project = CloudProject.load(TEMPLATES / "azure-web-app-front-door.infragram.json")
    if presentation:
        project = project.model_copy(
            update={"presentation": project.presentation.model_copy(update=presentation)}
        )
    return project


def _block(svg: str) -> ET.Element | None:
    return ET.fromstring(svg.split("?>", 1)[-1]).find(f".//{SVG}g[@data-title-block]")


def _lines(block: ET.Element, kind: str) -> list[str]:
    return [
        text.text or ""
        for text in block.iter(f"{SVG}text")
        if text.get(f"data-{kind}-line") is not None
    ]


def _view(svg: str) -> tuple[float, float, float, float]:
    box = re.search(r'<svg\b[^>]*\bviewBox="([^"]+)"', svg)
    assert box
    x, y, w, h = (float(n) for n in box.group(1).split())
    return x, y, w, h


# -- drawn by default, off on request ------------------------------------------


def test_the_static_picture_carries_the_title_and_description_above_the_drawing() -> None:
    project = _project()
    svg = render_project_svg(project)
    block = _block(svg)
    assert block is not None, "the title block is drawn by default"
    assert " ".join(_lines(block, "title")) == project.title
    assert " ".join(_lines(block, "description")).replace("…", "") in project.description
    # inside the picture, and above every frame and card the drawing draws
    x, y, _w, _h = _view(svg)
    texts = list(block.iter(f"{SVG}text"))
    assert all(float(text.get("y")) - float(text.get("font-size")) >= y for text in texts)
    picture = _checker().read_picture(svg)
    drawn = [*picture.frames.values(), *picture.nodes.values()]
    assert drawn
    assert max(float(t.get("y")) for t in texts) < min(box.top for box in drawn)
    left = min(box.left for box in drawn)
    assert all(float(t.get("x")) >= left - 1 for t in texts), "left-aligned with the drawing"
    assert texts[0].get("font-weight") == str(metrics.title_block().title_weight)


def test_the_title_takes_the_ink_and_the_description_the_secondary_colour() -> None:
    from infragram.builders.architecture import load_theme

    theme = load_theme("azure")
    block = _block(render_project_svg(_project()))
    assert block is not None
    title = next(block.iter(f"{SVG}text"))
    assert title.get("fill") == theme["ink"]
    descriptions = [
        t for t in block.iter(f"{SVG}text") if t.get("data-description-line") is not None
    ]
    assert descriptions and all(t.get("fill") == theme["muted"] for t in descriptions)


def test_the_dark_picture_takes_the_dark_canvas_ink() -> None:
    from infragram.editor.tokens import canvas_tokens

    tokens = canvas_tokens("dark")
    block = _block(render_project_svg(_project(), theme="dark"))
    assert block is not None
    fills = {t.get("fill") for t in block.iter(f"{SVG}text")}
    assert tokens["--text-canvas"] in fills and tokens["--text-secondary"] in fills


def test_the_document_switch_turns_the_title_block_off() -> None:
    assert _block(render_project_svg(_project(title_block=False))) is None


def test_the_editor_hides_the_static_block_and_draws_its_own_into_exports() -> None:
    html = render_project_html(_project())
    assert "data-title-block" in extract_svg(html), "the page's static picture carries it"
    # the canvas hides it; every export removes it and draws the runtime's own
    assert re.search(
        r"\[data-title-block\]'\)\s*\.forEach\(child => \{ child\.style\.display = 'none'", RUNTIME
    )
    assert (
        "[data-export-title],[data-title-block]').forEach(element => element.remove())" in RUNTIME
    )
    assert "titleBlockSvg(titleBlock, colors)" in RUNTIME
    state = json.loads(
        re.search(r'<script[^>]*id="infragram-editor-state"[^>]*>(.*?)</script>', html, re.S)
        .group(1)
        .replace("\\u003c", "<")
    )
    assert state["canvas"]["titleBlock"] is True
    assert state["canvas"]["fixedSize"] is False
    off = render_project_html(_project(title_block=False))
    assert '"titleBlock":false' in off


def test_the_page_saves_the_choice_back_into_the_document() -> None:
    assert "project.presentation.title_block = state.canvas.titleBlock !== false;" in RUNTIME
    page = render_project_html(_project())
    assert 'data-legend-setting="titleBlock"' in page, "the download menu offers Include title"
    # one control, in the menu: the Diagram tab's copy of it went (test_export_menu.py)
    assert "Include title" in page and "Title in exports" not in page


def test_a_diagram_file_can_switch_it_off() -> None:
    with Diagram("Orders", "Orders and their database.", title_block=False) as diagram:
        compute.VirtualMachine("api") >> databases.SQLDatabase("db")
    assert diagram.to_project().presentation.title_block is False
    with Diagram("Orders", "Orders and their database.") as diagram:
        compute.VirtualMachine("api") >> databases.SQLDatabase("db")
    assert diagram.to_project().presentation.title_block is True


def test_no_title_on_the_command_line_reaches_the_document() -> None:
    template = TEMPLATES / "azure-web-app-front-door.infragram.json"
    parser = export_project.build_parser()
    project = CloudProject.load(template)
    off = options.with_overrides(project, parser.parse_args([str(template), "--no-title"]))
    assert off.presentation.title_block is False
    kept = options.with_overrides(project, parser.parse_args([str(template)]))
    assert kept.presentation.title_block is True


def test_an_old_document_without_the_field_draws_the_title() -> None:
    payload = json.loads((TEMPLATES / "azure-web-app-front-door.infragram.json").read_text("utf-8"))
    payload["presentation"].pop("title_block", None)
    assert CloudProject.model_validate(payload).presentation.title_block is True


# -- the layout rules -----------------------------------------------------------


def test_lines_wrap_between_words_and_end_with_an_ellipsis_when_cut() -> None:
    assert wrap("one two three four", 9, 3) == ["one two", "three", "four"]
    assert wrap("one two three four", 9, 2) == ["one two", "three…"]
    assert wrap("abcdefghijkl", 5, 4) == ["abcde", "fghij", "kl"]
    assert wrap("", 10, 2) == []


def test_a_description_that_repeats_the_title_is_said_once() -> None:
    block = lay_out("Orders", "Orders", left=0, top=200, width=600)
    assert block is not None and block.title == ("Orders",) and block.description == ()


def test_the_block_grows_with_a_wide_drawing_and_stops_at_its_ceiling() -> None:
    spec = metrics.title_block()
    narrow = lay_out("T", "D", left=0, top=500, width=800)
    wide = lay_out("T", "D", left=0, top=500, width=10_000)
    assert narrow is not None and wide is not None
    assert narrow.title_size == spec.title_size
    assert wide.title_size == int(spec.title_size * spec.max_scale)
    assert narrow.bottom + narrow.gap == 500, "its last line stands gap above the drawing"


def test_a_fixed_canvas_drops_what_it_has_no_room_for() -> None:
    spec = metrics.title_block()
    roomy = lay_out("Title", "A description", left=0, top=200, width=600, room=200)
    assert roomy is not None and roomy.description
    tight = lay_out(
        "Title",
        "A description",
        left=0,
        top=0,
        width=600,
        room=spec.edge + spec.gap + spec.title_line,
    )
    assert tight is not None and tight.title == ("Title",) and tight.description == ()
    assert tight.top >= -spec.edge - spec.gap - spec.title_line
    assert lay_out("Title", "x", left=0, top=0, width=600, room=10) is None


# -- presets keep their size ----------------------------------------------------


@pytest.mark.parametrize("slug", ["azure-api"])
def test_a_document_size_preset_keeps_its_size_with_the_title(slug: str) -> None:
    project = CloudProject.load(TEMPLATES / f"{slug}.infragram.json")
    preset = SIZE_PRESETS[project.presentation.size]
    svg = render_project_svg(project)
    assert _view(svg) == (0, 0, preset.width, preset.height)
    block = _block(svg)
    assert block is not None
    for text in block.iter(f"{SVG}text"):
        assert float(text.get("y")) - float(text.get("font-size")) >= 0


@pytest.mark.parametrize("size", [name for name, preset in SIZE_PRESETS.items() if preset.width])
def test_a_framed_picture_holds_its_title_inside_the_preset(size: str) -> None:
    svg = render_project_svg(_project(), background="paper")
    framed = frame_svg(svg, size)
    preset = SIZE_PRESETS[size]
    assert f'width="{preset.width}"' in framed and f'height="{preset.height}"' in framed
    x, y, w, h = _view(framed)
    block = _block(framed)
    assert block is not None
    extent = block.find(f"{SVG}rect")
    assert float(extent.get("y")) >= y and float(extent.get("x")) >= x
    assert float(extent.get("x")) + float(extent.get("width")) <= x + w


# -- the checker ----------------------------------------------------------------


def _checker():
    import importlib.util

    path = skill_assets().parent / "scripts" / "project_check.py"
    spec = importlib.util.spec_from_file_location("project_check_title", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_the_checker_accepts_the_title_and_finds_one_cut_off() -> None:
    checker = _checker()
    project = _project()
    svg = render_project_svg(project)
    errors: list[str] = []
    checker.check_svg(svg, errors, project.model_dump(mode="json"))
    assert errors == []
    x, y, w, h = _view(svg)
    clipped = re.sub(
        r'(<svg\b[^>]*\bviewBox=")[^"]+"', rf'\g<1>{x:g} {y + 60:g} {w:g} {h - 60:g}"', svg, count=1
    )
    errors = []
    checker.check_svg(clipped, errors, project.model_dump(mode="json"))
    assert any("title block line" in error and "cut off" in error for error in errors), errors


# -- both renderers lay it out alike ---------------------------------------------


CASES = [
    ("AI platform on Azure", "A short description.", 40, 120, 900, None),
    ("Orders", "Orders", 12, 80, 200, None),
    (
        "A rather long title that has to wrap onto a second line on a narrow drawing",
        " ".join(["word"] * 120),
        0,
        300,
        300,
        None,
    ),
    ("Wide", "Scaled with the drawing " * 10, 64, 140, 2600, None),
    ("Fixed", "One line that may not fit " * 4, 32, 96, 880, 96),
    ("Tight", "Dropped", 32, 60, 880, 60),
    ("Supercalifragilisticexpialidocious" * 3, "", 0, 100, 100, None),
    ("Ünïcödé — 日本語のタイトル", "naïve café ✓ " * 20, 5.5, 101.25, 640.5, None),
]


def test_the_editor_and_the_static_renderer_lay_the_block_out_alike() -> None:
    pytest.importorskip("playwright.sync_api")
    from infragram.exports import browser_missing
    from infragram.exports.browser import _launch, _playwright, _session

    if browser_missing():
        pytest.skip("no browser to run the editor's layout in")
    start = RUNTIME.index("  const titleBlockScale")
    end = RUNTIME.index("  const titleBlockSvg")
    source = (
        "const TITLE_BLOCK = "
        + json.dumps(metrics.spec()["title_block"])
        + ";\n"
        + RUNTIME[start:end]
    )
    script = (
        "cases => {" + source + "return cases.map(([t, d, left, top, width, room]) => {"
        "const b = titleBlockLayout(t, d, {left, top, width, room});"
        "return b && {x: b.x, top: b.top, height: b.height, titles: b.titles, "
        "descriptions: b.descriptions, titleSize: b.titleSize, descSize: b.descSize}; }); }"
    )
    sync_playwright, playwright_error = _playwright()
    with _session(sync_playwright) as playwright:
        browser = _launch(playwright, playwright_error)
        try:
            page = browser.new_page()
            editor = page.evaluate(script, [list(case) for case in CASES])
        finally:
            browser.close()
    for case, theirs in zip(CASES, editor, strict=True):
        title, description, left, top, width, room = case
        ours = lay_out(title, description, left=left, top=top, width=width, room=room)
        if ours is None:
            assert theirs is None, case
            continue
        assert theirs == {
            "x": ours.x,
            "top": ours.top,
            "height": ours.height,
            "titles": list(ours.title),
            "descriptions": list(ours.description),
            "titleSize": ours.title_size,
            "descSize": ours.desc_size,
        }, case


def test_the_runtime_reads_the_numbers_from_the_file() -> None:
    assert "const TITLE_BLOCK = Object.freeze({...METRICS.title_block});" in RUNTIME
    for name in ("title_size", "title_line", "desc_size", "desc_line", "desc_gap", "gap", "edge"):
        assert f"TITLE_BLOCK.{name}" in RUNTIME, name


def test_the_draw_io_file_carries_the_title_as_text_that_reads_back_as_notes(
    tmp_path: Path,
) -> None:
    from infragram.convert import read_diagrams
    from infragram.exports.drawio import render_project_drawio

    project = _project()
    drawing = tmp_path / "titled.drawio"
    drawing.write_text(render_project_drawio(project), encoding="utf-8")
    root = ET.fromstring(drawing.read_text(encoding="utf-8"))
    assert root.find(".//mxCell[@infragram_role='title']").get("value") == project.title
    sketch = read_diagrams(drawing)[0]
    assert f"Title: {project.title}" in sketch.notes
    plain = render_project_drawio(_project(title_block=False))
    assert 'infragram_role="title"' not in plain
