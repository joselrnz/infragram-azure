"""Draw diagrams sharp and cut them into 1:1 tiles, to look at the lines up close.

A picture can pass every checker and still look rough when someone zooms in
on an export: an arrowhead too small to read as a head, two wires crossing
with nothing to say which way each goes, a wire sitting on a frame border, a
corner that is a hard square elbow. This draws a set of examples the way the
editor exports them (the SVG), renders each SVG in Chromium at a device scale
factor of 2 or 3, and cuts the render into tiles that are shown 1:1, never
enlarged, so every tile is what a reader sees zoomed in.

Run from the repository root::

    PYTHONPATH=src python scripts/tools/zoom-audit.py --out OUT
    PYTHONPATH=src python scripts/tools/zoom-audit.py --out OUT \\
        --examples examples/azure_ai_platform.py --themes dark --scale 3

Each diagram lands in ``OUT/<name>-<theme>/``: the exported ``.svg``, the
whole render (``full.png``) and the tiles (``tile-r<row>c<col>.png``).
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = next(path for path in Path(__file__).resolve().parents if (path / ".claude-plugin").is_dir())
sys.path.insert(0, str(ROOT / "src"))

TEMPLATES = ROOT / "skills" / "infragram-azure" / "assets" / "templates" / "cloud"
#: The examples looked at by default: the dense AI platform, the disaster
#: recovery drawing, and two gallery templates with many crossings.
DEFAULT_EXAMPLES = (
    ROOT / "examples" / "azure_ai_platform.py",
    ROOT / "examples" / "azure_dr_strategies.py",
    TEMPLATES / "azure-hub-spoke-landing-zone.infragram.json",
    TEMPLATES / "azure-api.infragram.json",
)
#: Chromium refuses a screenshot wider or taller than this many device pixels.
MAX_SIDE = 16384


def name_of(example: Path) -> str:
    return example.name.removesuffix(".infragram.json").removesuffix(".py").replace("_", "-")


def export_svg(example: Path, theme: str, folder: Path) -> Path:
    """Export ``example`` to an SVG in ``theme`` the way a user does."""
    command = "export:project" if example.name.endswith(".infragram.json") else "compose"
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            "-m",
            "infragram",
            command,
            str(example),
            "--formats",
            "svg",
            "--no-prices",
            "--theme",
            theme,
            "--output-dir",
            str(folder),
        ],
        check=True,
        cwd=ROOT,
        capture_output=True,
        env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")},
    )
    found = sorted(folder.glob("*.svg"))
    if not found:
        raise SystemExit(f"{example}: no SVG was written to {folder}")
    return found[0]


def render(svg: Path, scale: float, out: Path) -> tuple[int, int]:
    """Render ``svg`` in Chromium at ``scale`` device pixels a pixel."""
    import re

    from playwright.sync_api import sync_playwright

    text = svg.read_text(encoding="utf-8")
    head = text[: text.index(">", text.index("<svg")) + 1]
    sizes = [re.search(rf'\s{name}="([\d.]+)"', head) for name in ("width", "height")]
    if sizes[0] is None or sizes[1] is None:
        raise SystemExit(f"{svg}: the SVG gives no width and height")
    width, height = (math.ceil(float(found[1])) for found in sizes if found is not None)
    if max(width, height) * scale > MAX_SIDE:
        scale = MAX_SIDE / max(width, height)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(
            viewport={"width": width, "height": height}, device_scale_factor=scale
        )
        page.goto(svg.resolve().as_uri())
        page.wait_for_timeout(300)
        page.screenshot(path=str(out), full_page=False, omit_background=False)
        browser.close()
    return width, height


def tiles(full: Path, folder: Path, size: tuple[int, int]) -> int:
    """Cut the render into 1:1 tiles of ``size`` device pixels."""
    from PIL import Image

    image = Image.open(full)
    tile_w, tile_h = size
    count = 0
    for row in range(math.ceil(image.height / tile_h)):
        for col in range(math.ceil(image.width / tile_w)):
            box = (
                col * tile_w,
                row * tile_h,
                min(image.width, (col + 1) * tile_w),
                min(image.height, (row + 1) * tile_h),
            )
            image.crop(box).save(folder / f"tile-r{row}c{col}.png")
            count += 1
    return count


def audit(example: Path, theme: str, out: Path, scale: float, size: tuple[int, int]) -> str:
    folder = out / f"{name_of(example)}-{theme}"
    for old in folder.glob("tile-*.png"):
        old.unlink()
    svg = export_svg(example, theme, folder)
    full = folder / "full.png"
    width, height = render(svg, scale, full)
    count = tiles(full, folder, size)
    return f"{folder.name}: {width}x{height} at {scale:g}x, {count} tiles"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, type=Path, help="where the renders go")
    parser.add_argument(
        "--examples", nargs="*", type=Path, default=list(DEFAULT_EXAMPLES), help="diagram files"
    )
    parser.add_argument("--themes", default="light,dark", help="comma-separated themes")
    parser.add_argument("--scale", type=float, default=2.0, help="device pixels a pixel (2 or 3)")
    parser.add_argument(
        "--tile", default="1200x900", help="tile size in device pixels, WIDTHxHEIGHT"
    )
    parser.add_argument("--jobs", type=int, default=3, help="exports run at once")
    options = parser.parse_args(argv)
    tile_w, tile_h = (int(part) for part in options.tile.lower().split("x"))
    size = (tile_w, tile_h)
    jobs = [
        (example.resolve(), theme)
        for example in options.examples
        for theme in options.themes.split(",")
    ]
    with ThreadPoolExecutor(max_workers=max(1, options.jobs)) as pool:
        for line in pool.map(
            lambda job: audit(job[0], job[1], options.out, options.scale, size), jobs
        ):
            print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
