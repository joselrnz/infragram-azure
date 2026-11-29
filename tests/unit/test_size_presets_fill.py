"""A size preset fills its canvas, and says when the text comes out too small to read.

``--size slide-16x9`` used to shrink the whole picture into the canvas with
the crop's margin still round it, so the drawing sat in a wide white border
and its small text came out 3 to 4 px high. The crop's margin now comes off
first, so the drawing fills the canvas up to the preset's own margin, never
past it (the promise exports/presets.py makes), and an export whose text
still comes out under 9 px says so and points at ``--view``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from infragram.exports import export_project
from infragram.exports.framing import (
    MIN_TEXT_PX,
    SIZES,
    frame_size,
    frame_svg,
    framed_text_px,
    smallest_text,
)
from infragram.exports.project import _small_text_note
from infragram.paths import skill_assets
from infragram.projects import CloudProject
from infragram.projects.views import frames_of

TEMPLATES = skill_assets() / "templates" / "cloud"


def _picture(width: float, height: float, *, x: float = 0, y: float = 0, font: float = 12) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="{x} {y} {width} {height}" width="{width}" height="{height}">'
        f'<rect data-export-background="" x="{x}" y="{y}" width="{width}" height="{height}" '
        f'fill="#fff"/><text x="10" y="20" font-size="{font}">a</text></svg>\n'
    )


def _view(svg: str) -> tuple[float, ...]:
    tag = re.search(r"<svg\b[^>]*>", svg).group(0)
    return tuple(float(n) for n in re.search(r'viewBox="([^"]+)"', tag).group(1).split())


# -- review 2: a preset fills its frame ---------------------------------------------


def test_a_preset_takes_the_crop_margin_off_and_fills_up_to_its_own() -> None:
    # a 900 x 300 drawing cropped with 50 all round, on a 1280 x 720 slide
    # with a 40 margin: the width fills 1200 px, so 900 units are 1200 px
    framed = frame_svg(_picture(1000, 400), "slide-16x9", inset=50)
    assert 'width="1280"' in framed and 'height="720"' in framed
    assert _view(framed) == (20, -70, 960, 540)
    ground = re.search(r"<rect data-export-background=\"\"[^>]*/>", framed).group(0)
    assert 'x="20"' in ground and 'y="-70"' in ground and 'width="960"' in ground


@pytest.mark.parametrize("size", [name for name in SIZES if name != "fit"])
@pytest.mark.parametrize("shape", [(3000, 500), (500, 3000), (1000, 1000), (6400, 4300)])
def test_every_preset_fills_one_side_and_never_overflows(size: str, shape) -> None:
    """The promise exports/presets.py makes: the picture is the preset's size,
    never more; the drawing reaches the preset's margin on one axis and keeps
    its proportions on the other, centred."""
    width, height, margin = frame_size(size)
    w, h = shape
    framed = frame_svg(_picture(w + 96, h + 96, x=-48, y=-48), size, inset=48)
    _, _, window_w, window_h = _view(framed)
    scale = width / window_w
    assert abs(scale - height / window_h) < 1e-3, "the canvas keeps the drawing's proportions"
    across, down = w * scale, h * scale
    assert across <= width - 2 * margin + 0.05 and down <= height - 2 * margin + 0.05
    assert min(width - 2 * margin - across, height - 2 * margin - down) < 0.05, "one side fills"
    left, top, _, _ = _view(framed)
    assert abs((left + window_w / 2) - w / 2) < 0.02 and abs((top + window_h / 2) - h / 2) < 0.02


def test_an_inset_larger_than_the_picture_still_leaves_a_drawing() -> None:
    framed = frame_svg(_picture(40, 40), "slide-16x9", inset=500)
    _, _, w, h = _view(framed)
    assert w > 0 and h > 0


def test_fit_is_left_as_drawn_and_reports_no_framed_text() -> None:
    picture = _picture(4000, 2000)
    assert frame_svg(picture, "fit", inset=48) == picture
    assert framed_text_px(picture, "fit") is None


def test_the_smallest_text_is_measured_at_the_presets_size() -> None:
    picture = _picture(4000, 2000, font=10)
    assert smallest_text(picture) == 10
    # 4000 x 2000 on 1200 x 640 inside the slide's margin: 0.3 px a unit
    assert framed_text_px(picture, "slide-16x9") == pytest.approx(3.0)
    assert framed_text_px(_picture(1200, 600, font=12), "slide-16x9") >= MIN_TEXT_PX


def test_text_too_small_on_a_preset_is_said_with_a_way_out() -> None:
    project = CloudProject.load(TEMPLATES / "azure-web-app-front-door.infragram.json")
    note = _small_text_note(project, _picture(4000, 2000, font=10), "slide-16x9", 0)
    assert note is not None
    assert "about 3.0 px" in note and "1280x720" in note and "--view <frame>" in note
    assert any(frame.id in note for _, frame in frames_of(project)), "names frames to view"
    assert _small_text_note(project, _picture(1200, 600, font=12), "slide-16x9", 0) is None


def test_the_export_carries_the_note_and_the_framed_svg(tmp_path: Path) -> None:
    project = CloudProject.load(TEMPLATES / "azure-web-app-front-door.infragram.json")

    def huge(page: Path, output: Path) -> None:
        output.write_text(_picture(4000, 2000, font=10), encoding="utf-8")

    result = export_project(
        project, tmp_path, formats=("svg",), svg_renderer=huge, size="slide-16x9", embed=False
    )
    assert any("--view" in note and "slide-16x9" in note for note in result.notes)
    svg = result.svg.read_text(encoding="utf-8")
    # an injected renderer's crop is its own: nothing is cut from it
    assert _view(svg) == pytest.approx((-133.33, -200, 4266.67, 2400), abs=0.01)
    quiet = export_project(
        project,
        tmp_path / "fit",
        formats=("svg",),
        svg_renderer=huge,
        size="fit",
        embed=False,
    )
    assert not any("--view" in note for note in quiet.notes)
