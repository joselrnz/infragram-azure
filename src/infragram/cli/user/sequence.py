"""``infragram-azure sequence``: export a sequence diagram -- a Python file written
with :class:`infragram.sequence.Sequence`, a Mermaid ``sequenceDiagram``
(``.mmd``, ``.md`` with one block) or a ``.sequence.json`` document -- to
SVG, PNG, Mermaid and the document.
"""

from __future__ import annotations

import argparse
import re
import runpy
import sys
from pathlib import Path

__all__ = ["main"]

FORMATS = ("svg", "png", "html", "mermaid", "drawio", "json")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="infragram-azure sequence",
        description="Export a sequence diagram (a Python file using infragram.sequence, a Mermaid "
        "sequenceDiagram or a .sequence.json document) to SVG, PNG, Mermaid and JSON.",
    )
    parser.add_argument("source", type=Path, help="the .py, .mmd, .md or .sequence.json file")
    parser.add_argument(
        "--formats",
        default="svg,png",
        help=f"comma-separated: {', '.join(FORMATS)} (default svg,png)",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path("dist"), help="where (default dist)"
    )
    parser.add_argument(
        "--scale", type=float, default=2.0, help="the PNG's pixels per unit, 1 to 4 (default 2)"
    )
    parser.add_argument(
        "--no-title", action="store_true", help="leave the title and description off the picture"
    )
    return parser


def load(source: Path):
    """The sequence a file holds."""
    from ...sequence import SequenceDocument, latest_sequence, read_sequence_mermaid

    text = source.read_text(encoding="utf-8")
    if source.suffix == ".py":
        before = latest_sequence()
        namespace = runpy.run_path(str(source), run_name="__infragram_sequence__")
        found = namespace.get("SEQUENCE") or latest_sequence()
        if found is None or found is before:
            raise ValueError(f"{source.name} writes no `with Sequence(...)`")
        return getattr(found, "document", found)
    if source.name.endswith(".json"):
        return SequenceDocument.model_validate_json(text)
    block = re.search(r"```mermaid\s*\n(.*?)```", text, re.S)
    slug = re.sub(r"[^a-z0-9]+", "-", source.stem.split(".")[0].casefold()).strip("-") or "sequence"
    return read_sequence_mermaid(block.group(1) if block else text, slug=slug)


def main(argv: list[str] | None = None) -> int:
    from ...exports.browser import browser_missing, playwright_svg_to_png
    from ...sequence import render_sequence_svg, write_sequence_drawio, write_sequence_mermaid

    options = _parser().parse_args(sys.argv[1:] if argv is None else argv)
    formats = [f.strip().casefold() for f in options.formats.split(",") if f.strip()]
    unknown = sorted(set(formats) - set(FORMATS))
    if unknown or not formats:
        print(f"ERROR: formats are {', '.join(FORMATS)}, not {', '.join(unknown)}", file=sys.stderr)
        return 2
    if not 1 <= options.scale <= 4:
        print("ERROR: --scale is 1 to 4", file=sys.stderr)
        return 2
    try:
        doc = load(options.source)
        svg = render_sequence_svg(doc, title_block=not options.no_title)
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    out = options.output_dir
    out.mkdir(parents=True, exist_ok=True)
    written: list[tuple[str, Path]] = []
    svg_path = out / f"{doc.slug}.svg"
    if "svg" in formats or "png" in formats:
        svg_path.write_text(svg, encoding="utf-8", newline="\n")
        if "svg" in formats:
            written.append(("SVG", svg_path))
    if "png" in formats:
        missing = browser_missing()
        if missing:
            print(f"ERROR: cannot write the PNG: {missing}", file=sys.stderr)
            return 2
        png_path = out / f"{doc.slug}.png"
        playwright_svg_to_png(svg_path, png_path, options.scale, transparent=False)
        if "svg" not in formats:
            svg_path.unlink()
        written.append(("PNG", png_path))
    if "mermaid" in formats:
        path = out / f"{doc.slug}.mmd"
        path.write_text(write_sequence_mermaid(doc), encoding="utf-8", newline="\n")
        written.append(("MERMAID", path))
    if "drawio" in formats:
        path = out / f"{doc.slug}.drawio"
        drawio = write_sequence_drawio(doc, title_block=not options.no_title)
        path.write_text(drawio, encoding="utf-8", newline="\n")
        written.append(("DRAWIO", path))
    if "json" in formats:
        path = out / f"{doc.slug}.sequence.json"
        path.write_text(doc.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
        written.append(("JSON", path))
    if "html" in formats:
        from ...exports.diagram_page import render_diagram_page

        path = out / f"{doc.slug}.html"
        page = render_diagram_page(
            slug=doc.slug,
            title=doc.title,
            kind="Sequence diagram",
            svg=svg,
            texts={
                "mermaid": write_sequence_mermaid(doc),
                "drawio": write_sequence_drawio(doc, title_block=not options.no_title),
                "json": doc.model_dump_json(indent=1) + "\n",
            },
            json_suffix=".sequence.json",
        )
        path.write_text(page, encoding="utf-8", newline="\n")
        written.append(("HTML", path))
    print(
        f"SEQUENCE {doc.slug} | {len(doc.participants)} participants, {len(doc.messages())} messages"
    )
    for label, path in written:
        print(f"{label:8} {path} ({path.stat().st_size} bytes)")
    return 0
