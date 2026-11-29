"""``infragram-azure classes`` and ``infragram-azure erd``: export a class diagram or an
entity-relationship diagram -- a Python file written with
:mod:`infragram.uml`, a Mermaid ``classDiagram`` / ``erDiagram`` (``.mmd``,
or a ``.md`` with one block) or the JSON document -- to SVG, PNG, Mermaid
and the document.
"""

from __future__ import annotations

import argparse
import re
import runpy
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = ["classes_main", "erd_main"]

FORMATS = ("svg", "png", "html", "mermaid", "drawio", "json")


@dataclass(frozen=True)
class _Kind:
    command: str
    what: str
    suffix: str
    latest: Callable[[], Any]
    document: Any
    read: Callable[..., Any]
    write: Callable[[Any], str]
    render: Callable[..., str]
    drawio: Callable[..., str]
    counts: Callable[[Any], str]


def _kinds() -> dict[str, _Kind]:
    from ...uml import classes, drawio, erd

    return {
        "classes": _Kind(
            "classes",
            "a class diagram (a Python file using infragram.uml.ClassDiagram, a Mermaid "
            "classDiagram or a .classes.json)",
            ".classes.json",
            classes.latest_class_diagram,
            classes.ClassDocument,
            classes.read_class_mermaid,
            classes.write_class_mermaid,
            classes.render_class_svg,
            drawio.write_class_drawio,
            lambda d: f"{len(d.classes)} classes, {len(d.relations)} relations",
        ),
        "erd": _Kind(
            "erd",
            "an entity-relationship diagram (a Python file using infragram.uml.ERDiagram, a "
            "Mermaid erDiagram or an .erd.json)",
            ".erd.json",
            erd.latest_er_diagram,
            erd.ERDocument,
            erd.read_er_mermaid,
            erd.write_er_mermaid,
            erd.render_er_svg,
            drawio.write_er_drawio,
            lambda d: f"{len(d.entities)} entities, {len(d.relationships)} relationships",
        ),
    }


def _parser(kind: _Kind) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f"infragram {kind.command}",
        description=f"Export {kind.what} to SVG, PNG, Mermaid and JSON.",
    )
    parser.add_argument("source", type=Path, help=f"the .py, .mmd, .md or {kind.suffix} file")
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


def _load(kind: _Kind, source: Path):
    text = source.read_text(encoding="utf-8")
    if source.suffix == ".py":
        before = kind.latest()
        namespace = runpy.run_path(str(source), run_name=f"__infragram_{kind.command}__")
        found = namespace.get("DIAGRAM") or kind.latest()
        if found is None or found is before:
            raise ValueError(f"{source.name} writes no {kind.command} diagram")
        return getattr(found, "document", found)
    if source.name.endswith(".json"):
        return kind.document.model_validate_json(text)
    block = re.search(r"```mermaid\s*\n(.*?)```", text, re.S)
    slug = re.sub(r"[^a-z0-9]+", "-", source.stem.split(".")[0].casefold()).strip("-")
    return kind.read(block.group(1) if block else text, slug=slug or kind.command)


def _main(command: str, argv: list[str] | None) -> int:
    from ...exports.browser import browser_missing, playwright_svg_to_png

    kind = _kinds()[command]
    options = _parser(kind).parse_args(sys.argv[1:] if argv is None else argv)
    formats = [f.strip().casefold() for f in options.formats.split(",") if f.strip()]
    unknown = sorted(set(formats) - set(FORMATS))
    if unknown or not formats:
        print(f"ERROR: formats are {', '.join(FORMATS)}, not {', '.join(unknown)}", file=sys.stderr)
        return 2
    if not 1 <= options.scale <= 4:
        print("ERROR: --scale is 1 to 4", file=sys.stderr)
        return 2
    try:
        doc = _load(kind, options.source)
        svg = kind.render(doc, title_block=not options.no_title)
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
        path.write_text(kind.write(doc), encoding="utf-8", newline="\n")
        written.append(("MERMAID", path))
    if "drawio" in formats:
        path = out / f"{doc.slug}.drawio"
        path.write_text(
            kind.drawio(doc, title_block=not options.no_title), encoding="utf-8", newline="\n"
        )
        written.append(("DRAWIO", path))
    if "json" in formats:
        path = out / f"{doc.slug}{kind.suffix}"
        path.write_text(doc.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
        written.append(("JSON", path))
    if "html" in formats:
        from ...exports.diagram_page import render_diagram_page

        path = out / f"{doc.slug}.html"
        page = render_diagram_page(
            slug=doc.slug,
            title=doc.title,
            kind="Class diagram" if command == "classes" else "Schema",
            svg=svg,
            texts={
                "mermaid": kind.write(doc),
                "drawio": kind.drawio(doc, title_block=not options.no_title),
                "json": doc.model_dump_json(indent=1) + "\n",
            },
            json_suffix=kind.suffix,
        )
        path.write_text(page, encoding="utf-8", newline="\n")
        written.append(("HTML", path))
    print(f"{command.upper()} {doc.slug} | {kind.counts(doc)}")
    for label, path in written:
        print(f"{label:8} {path} ({path.stat().st_size} bytes)")
    return 0


def classes_main(argv: list[str] | None = None) -> int:
    return _main("classes", argv)


def erd_main(argv: list[str] | None = None) -> int:
    return _main("erd", argv)
