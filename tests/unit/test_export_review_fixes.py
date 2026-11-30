"""Fixes from the export-polish review (2026-11-29).

- The static renderer's per-render tables are each thread's own, so
  ``export:set --jobs N`` draws every diagram as it draws one alone.
- The record of what an export wrote is best effort: a cache out of reach
  never fails an export that already wrote its files.
- "Text too small" counts the picture's own text, not an icon's artwork or
  a size in em.
- The title block drops a description equal to its title by the same rule
  as the editor's ``titleBlockLayout``.
"""

from __future__ import annotations

import importlib
import threading
from pathlib import Path

from infragram.builders.title_block import lay_out
from infragram.exports import written
from infragram.exports.framing import framed_text_px, smallest_text

# the module: the package exports a function of the same name
render = importlib.import_module("infragram.builders.render")
ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "src" / "infragram" / "editor" / "runtime"


# ---------------------------------------------------------------- --jobs
def test_each_thread_keeps_its_own_render_tables():
    """One render clearing its tables leaves another thread's alone."""
    render._STATE_GROUNDS.clear()
    render._STATE_GROUNDS[1] = "#ffffff"
    cleared = threading.Event()

    def other_render() -> None:
        render._STATE_GROUNDS.clear()
        render._STATE_GROUNDS[2] = "#000000"
        cleared.set()

    worker = threading.Thread(target=other_render)
    worker.start()
    worker.join()
    assert cleared.is_set()
    assert dict(render._STATE_GROUNDS) == {1: "#ffffff"}
    for table in (
        render._ROUTE_CACHE,
        render._CAPTION_CACHE,
        render._FRAME_NODES,
        render._FRAME_OF,
        render._STATE_GROUNDS,
    ):
        assert isinstance(table, render._PerThread)
    render._STATE_GROUNDS.clear()


def test_diagrams_drawn_at_once_come_out_as_drawn_alone():
    """Four renders in threads give the same pictures as one after another."""
    from concurrent.futures import ThreadPoolExecutor

    from infragram.cli.user.templates import templates
    from infragram.exports.render import render_project_svg
    from infragram.projects import CloudProject

    # templates with frames, many wires and wires aimed at frames
    shipped = templates()
    names = [
        n
        for n in ("azure-hub-spoke-landing-zone", "azure-api", "azure-aks-baseline")
        if n in shipped
    ]
    names = names or sorted(shipped)[:2]
    projects = [CloudProject.load(shipped[name].path) for name in names] * 2
    alone = [render_project_svg(project) for project in projects]
    with ThreadPoolExecutor(max_workers=4) as pool:
        together = list(pool.map(render_project_svg, projects))
    assert together == alone


# ------------------------------------------------------ best-effort record
def test_an_unreachable_cache_never_fails_an_export(tmp_path, monkeypatch):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("a file where the cache would go\n", encoding="utf-8")
    monkeypatch.setenv("INFRAGRAM_CACHE", str(blocker / "cache"))
    picture = tmp_path / "out" / "shop.svg"
    picture.parent.mkdir()
    picture.write_text("<svg/>", encoding="utf-8")
    written.remember([picture])  # no error
    assert not written.untouched(picture)


# ------------------------------------------------------- smallest text
def test_smallest_text_counts_the_pictures_text_not_icon_artwork():
    svg = (
        '<svg viewBox="0 0 100 100"><defs><symbol id="i"><text font-size="3">x</text>'
        "</symbol><style>.a{font-size:0.8em}</style></defs>"
        '<text font-size="11">api</text><text style="font-size: 12px">db</text></svg>'
    )
    assert smallest_text(svg) == 11
    assert framed_text_px(svg, "fit") is None


# ---------------------------------------------------------- title block
def test_a_description_equal_to_the_title_is_dropped_as_the_editor_drops_it():
    """Python and the runtime compare with the same lower-casing: a
    description that differs from the title only under full case folding
    (ß and ss) is kept by both."""
    block = lay_out("STRASSE", "Straße", left=0, top=200, width=600)
    assert block is not None and block.description == ("Straße",)
    same = lay_out("Shop", "shop", left=0, top=200, width=600)
    assert same is not None and same.description == ()
    runtime = (RUNTIME / "15-overlays.js").read_text(encoding="utf-8")
    assert "description.toLowerCase() === title.toLowerCase()" in runtime
