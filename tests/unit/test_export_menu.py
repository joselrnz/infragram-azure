"""The page's download menu offers what the command line does, under its names.

Theme (light), display (the document's own), size (fit), title (on) and
legend are the command line's ``--theme``, ``--display``, ``--size`` and
``--no-title`` with their defaults, and they reach the PNG, SVG and draw.io
the menu downloads. The legend in exports is one control, in the menu; the
rows say what each file is; Download is a plain bordered button; a phone's
menu has a Close button.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from infragram.cli.user import options
from infragram.editor.ui.views.header import (
    EXPORT_DISPLAY_CHOICES,
    EXPORT_SIZE_CHOICES,
    EXPORT_THEME_CHOICES,
    PNG_SCALES,
    download_menu,
)
from infragram.exports.framing import SIZES, frame_svg
from infragram.exports.presets import SIZE_PRESETS
from infragram.exports.render import render_project_html
from infragram.paths import skill_assets
from infragram.projects import CloudProject

TEMPLATES = skill_assets() / "templates" / "cloud"
HEADER_CSS = Path(__file__).resolve().parents[2] / "src/infragram/editor/ui/views/header.css"


def _view(svg: str) -> tuple[float, ...]:
    tag = re.search(r"<svg\b[^>]*>", svg).group(0)
    return tuple(float(n) for n in re.search(r'viewBox="([^"]+)"', tag).group(1).split())


# -- review 18 and 19: the menu's options, names and words ---------------------------


def test_the_menu_offers_the_command_lines_options_under_its_names() -> None:
    assert {value for value, _ in EXPORT_THEME_CHOICES} <= set(options.THEMES)
    assert {value for value, _ in EXPORT_DISPLAY_CHOICES} <= set(options.DISPLAYS)
    assert {value for value, _ in EXPORT_SIZE_CHOICES} <= set(SIZES)
    assert set(PNG_SCALES) == {1, 2, 3, 4}
    menu = download_menu()
    for value, label in EXPORT_SIZE_CHOICES:
        preset = SIZE_PRESETS[value]
        option = re.search(rf'<option value="{re.escape(value)}"([^>]*)>{re.escape(label)}<', menu)
        assert option, value
        if preset.width:
            assert f'data-width="{preset.width}" data-height="{preset.height}"' in option.group(1)
            assert f'data-margin="{preset.margin}"' in option.group(1)


def test_the_menus_defaults_are_the_command_lines() -> None:
    menu = download_menu()
    assert re.search(r'aria-pressed="true"[^>]*data-export-theme-choice="light"', menu)
    assert re.search(r'<option value="fit"[^>]*selected>', menu)
    assert re.search(r'aria-pressed="true"[^>]*data-png-scale-choice="2"', menu)
    # no look pressed in the markup: the page presses the document's own
    assert not re.search(r'aria-pressed="true"[^>]*data-export-display-choice', menu)
    parser_defaults = {action.dest: action.default for action in _export_parser()._actions}
    assert parser_defaults["theme"] == "light" and parser_defaults["size"] == "fit"
    assert parser_defaults["display"] == "project"


def _export_parser():
    import argparse

    parser = argparse.ArgumentParser()
    options.add_export_options(parser, libraries="project")
    return parser


def test_the_menu_says_scale_and_names_each_file_plainly() -> None:
    menu = download_menu(("resources",))
    text = re.sub(r"<[^>]+>", "|", menu)
    for words in ("Scale", "Theme", "Display", "Size", "Include title", "Include legend"):
        assert f"|{words}|" in text, words
    for row in ("PNG image", "SVG vector", "draw.io file", "Template", "Editor page"):
        assert f"|{row}|" in text, row
    for heading in ("Picture", "Source", "Infrastructure"):
        assert f">{heading}</span>" in menu, heading
    for gone in ("PNG quality", "|Sharp|", "Ready to share", "Scalable vector", "Editable diagram"):
        assert gone not in text, gone
    assert "data-png-scale-label" in menu


def test_the_legend_in_exports_is_one_control_and_the_title_one_too() -> None:
    page = render_project_html(
        CloudProject.load(TEMPLATES / "azure-web-app-front-door.infragram.json")
    )
    assert page.count('data-legend-setting="exportLegend"') == 1
    assert page.count('data-legend-setting="titleBlock"') == 1
    assert "Legend in exports" not in page and "Title in exports" not in page
    assert page.count('data-legend-setting="showLegend"') == 1, "showing it on the page stays"


def test_download_is_a_bordered_button_and_a_phone_can_close_the_menu() -> None:
    menu = download_menu()
    summary = re.search(r"<summary [^>]*>", menu).group(0)
    assert "md-button--outlined" in summary and "md-button--filled" not in summary
    css = HEADER_CSS.read_text(encoding="utf-8")
    assert not re.search(
        r"download-menu>summary\{[^}]*background:var\(--md-sys-color-primary\)", css
    )
    assert re.search(r"<button [^>]*aria-label=\"Close\"[^>]*data-download-close", menu)
    assert re.search(r"max-width:599px\)\{[^@]*\.download-panel__close\{display:inline-grid", css)


# -- the menu in a browser: the options reach the files -----------------------------


def test_the_menus_options_reach_the_downloads(tmp_path: Path) -> None:
    pytest.importorskip("playwright.sync_api")
    from infragram.exports import browser_missing
    from infragram.exports.browser import _launch, _playwright, _session

    if browser_missing():
        pytest.skip("no browser to run the page in")
    project = CloudProject.load(TEMPLATES / "azure-web-app-front-door.infragram.json")
    page_file = tmp_path / "menu.html"
    page_file.write_text(render_project_html(project), encoding="utf-8")
    sync_playwright, playwright_error = _playwright()
    with _session(sync_playwright) as playwright:
        browser = _launch(playwright, playwright_error)
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(page_file.resolve().as_uri() + "?fresh=menu")
            page.wait_for_function("window.infragramEditor && !window.infragramEditor.failed")
            trigger = page.locator('summary[aria-label="Download"]')

            def grab(selector: str) -> str:
                if not page.locator("[data-download-menu]").evaluate("m => m.open"):
                    trigger.click()
                with page.expect_download() as info:
                    page.locator(selector).click()
                return Path(info.value.path()).read_text(encoding="utf-8")

            trigger.click()
            page.wait_for_function(
                "document.querySelector('[data-png-scale-label]').textContent.includes('px')"
            )
            assert re.fullmatch(
                r"2× · [\d,]+ × [\d,]+ px", page.locator("[data-png-scale-label]").inner_text()
            )
            own = project.presentation.display
            assert (
                page.locator('[data-export-display-choice][aria-pressed="true"]').get_attribute(
                    "data-export-display-choice"
                )
                == own
            )
            fit = grab("[data-download-svg]")
            fit_view = _view(fit)

            # Size: the slide the command line frames, from the same drawing
            trigger.click()
            page.locator("[data-export-size]").select_option("slide-16x9")
            slide = grab("[data-download-svg]")
            assert 'width="1280"' in re.search(r"<svg\b[^>]*>", slide).group(0)
            expected = _view(frame_svg(fit, "slide-16x9", inset=32))
            assert _view(slide) == pytest.approx(expected, abs=2)
            trigger.click()
            assert page.locator("[data-png-scale-label]").inner_text() == "2× · 2,560 × 1,440 px"

            # Theme and display: a dark picture of the other look; the page keeps its own
            other = "card" if own == "icon" else "icon"
            page.locator("[data-export-size]").select_option("fit")
            page.locator('[data-export-theme-choice="dark"]').click()
            page.locator(f'[data-export-display-choice="{other}"]').click()
            dark = grab("[data-download-svg]")
            ground = re.search(r'data-export-background=""[^>]*fill="([^"]+)"', dark)
            assert ground and ground.group(1).lower() not in ("#fff", "#ffffff", "white")
            assert _view(dark) != fit_view, "the other look is laid out for itself"
            drawio = grab("[data-download-drawio]")
            assert re.search(r'background="#(?!f{3}\b|f{6}\b)[0-9a-fA-F]+"', drawio)
            state = page.evaluate("window.infragramEditor.getState().canvas")
            assert state["displayMode"] == own and state["exportDisplay"] == other
            assert page.evaluate("document.body.dataset.workspacePalette") == "light"

            # Legend: the menu's one control reaches the picture
            assert "data-legend-strip" not in fit
            trigger.click()
            page.locator('[data-export-theme-choice="light"]').click()
            page.locator(f'[data-export-display-choice="{own}"]').click()
            page.get_by_role("checkbox", name="Include legend").check()
            assert "data-legend-strip" in grab("[data-download-svg]")

            # Escape and Close both hand the focus back to Download
            trigger.click()
            page.keyboard.press("Escape")
            assert not page.locator("[data-download-menu]").evaluate("m => m.open")
            assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Download"
            assert errors == []
            # a phone: the panel covers the page, and its Close button shows
            phone = browser.new_page(viewport={"width": 390, "height": 844})
            phone.goto(page_file.resolve().as_uri() + "?fresh=phone")
            phone.wait_for_function("window.infragramEditor && !window.infragramEditor.failed")
            phone.locator('summary[aria-label="Download"]').click()
            phone.get_by_role("button", name="Close", exact=True).click()
            assert not phone.locator("[data-download-menu]").evaluate("m => m.open")
            assert phone.evaluate("document.activeElement.getAttribute('aria-label')") == "Download"
            assert page.get_by_role("button", name="Close", exact=True).is_hidden(), (
                "a wide window closes the menu as a menu, without a Close button"
            )
        finally:
            browser.close()
