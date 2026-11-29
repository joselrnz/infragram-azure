"""Sequence, class and schema diagrams as draw.io files.

Each file is the picture's own layout: every box where the SVG puts it, every
line pinned to the shapes it joins, draw.io's own UML and crow's-foot ends,
and ``--formats drawio`` on ``infragram sequence``, ``classes`` and ``erd``.
"""

from __future__ import annotations

import re
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from infragram.cli.user.sequence import main as sequence_main
from infragram.cli.user.uml import classes_main, erd_main
from infragram.sequence import write_sequence_drawio
from infragram.uml import write_class_drawio, write_er_drawio
from infragram.uml.classes import class_layout
from infragram.uml.common import MARGIN, layered

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())
EXAMPLES = ROOT / "examples"


def _doc(example: str):
    namespace = runpy.run_path(str(EXAMPLES / example))
    found = namespace.get("d") or namespace.get("s")
    return found.document


def _cells(xml: str) -> dict[str, ET.Element]:
    root = ET.fromstring(xml)
    assert root.tag == "mxfile"
    cells = {cell.get("id"): cell for cell in root.iter("mxCell") if cell.get("id")}
    for wrapper in root.iter("object"):  # a cell with a tooltip: its id is on the wrapper
        (inner,) = wrapper.iter("mxCell")
        cells[wrapper.get("id")] = inner
    return cells


@pytest.mark.parametrize(
    ("example", "write"),
    [
        ("system_design_classes.py", write_class_drawio),
        ("system_design_schema.py", write_er_drawio),
        ("system_design_request_flow.py", write_sequence_drawio),
    ],
)
def test_every_line_joins_shapes_the_file_holds(example: str, write) -> None:
    cells = _cells(write(_doc(example)))
    edges = [c for c in cells.values() if c.get("edge") == "1"]
    assert edges
    for edge in edges:
        for end in ("source", "target"):
            if edge.get(end):
                assert edge.get(end) in cells, (edge.get("id"), end)
        if edge.get("source"):  # pinned where the picture draws it
            assert "exitPerimeter=0" in edge.get("style", "")
    assert cells["title"].get("value") and "Inter" in cells["title"].get("style", "")


def test_a_class_stands_where_the_picture_puts_it() -> None:
    doc = _doc("system_design_classes.py")
    cells = _cells(write_class_drawio(doc, title_block=False))
    boxes, links = class_layout(doc)
    layered(list(boxes.values()), links, MARGIN)
    for n, k in enumerate(doc.classes, start=1):
        geometry = cells[f"class-{n}"].find("mxGeometry")
        b = boxes[k.id]
        assert (float(geometry.get("x")), float(geometry.get("y"))) == pytest.approx(
            (b.x, b.y), abs=0.01
        )
        assert (float(geometry.get("width")), float(geometry.get("height"))) == pytest.approx(
            (b.w, b.h), abs=0.01
        )
    styles = " ".join(c.get("style", "") for c in cells.values() if c.get("edge") == "1")
    assert "endArrow=block;endFill=0" in styles  # implements: a hollow triangle
    assert "startArrow=diamondThin;startFill=1" in styles  # owns: a filled diamond
    assert "title" not in cells


def test_a_schema_keeps_columns_keys_and_crows_feet() -> None:
    doc = _doc("system_design_schema.py")
    xml = write_er_drawio(doc)
    cells = _cells(xml)
    columns = [c for c in cells if re.match(r"entity-\d+-column-\d+-name$", c)]
    assert len(columns) == sum(len(e.columns) for e in doc.entities)
    styles = " ".join(c.get("style", "") for c in cells.values() if c.get("edge") == "1")
    assert "startArrow=ERmandOne" in styles and "endArrow=ERzeroToMany" in styles
    assert "dashed=1" in styles  # the weak relationship


def test_a_sequence_keeps_lifelines_arrows_fragments_and_notes() -> None:
    doc = _doc("system_design_request_flow.py")
    cells = _cells(write_sequence_drawio(doc))
    styles = [c.get("style", "") for c in cells.values()]
    assert sum("shape=umlLifeline" in s for s in styles) == len(doc.participants)
    assert sum("shape=umlFrame" in s for s in styles) >= 2
    assert any("shape=note" in s for s in styles)
    messages = [c for c in cells.values() if (c.get("id") or "").startswith("message-")]
    assert len(messages) == len(doc.messages())
    assert any(m.get("value", "").startswith("1. ") for m in messages)
    heads = [
        c.get("value", "") for c in cells.values() if "shape=umlLifeline" in c.get("style", "")
    ]
    assert all(
        "xmlns" in __import__("base64").b64decode(src).decode()
        for h in heads
        for src in re.findall(r"base64,([A-Za-z0-9+/=]+)", h)
    )


def test_a_self_relation_is_a_loop_in_draw_io_too() -> None:
    from infragram.uml import ClassDiagram

    with ClassDiagram("Tree") as d:
        node = d.cls("Node")
        node.has(node, "children")
    (edge,) = [c for c in _cells(write_class_drawio(d.document)).values() if c.get("edge") == "1"]
    assert edge.get("source") == edge.get("target")
    assert len(edge.findall("mxGeometry/Array/mxPoint")) == 2


@pytest.mark.parametrize(
    ("main", "example"),
    [
        (classes_main, "system_design_classes.py"),
        (erd_main, "system_design_schema.py"),
        (sequence_main, "system_design_request_flow.py"),
    ],
)
def test_the_commands_write_a_drawio_file(tmp_path: Path, main, example: str) -> None:
    assert (
        main([str(EXAMPLES / example), "--formats", "drawio", "--output-dir", str(tmp_path)]) == 0
    )
    (written,) = tmp_path.glob("*.drawio")
    _cells(written.read_text(encoding="utf-8"))


def test_a_column_comment_is_the_tooltip_draw_io_shows() -> None:
    from infragram.uml import ERDiagram

    with ERDiagram("Notes") as d:
        d.entity("invoice", [("bigint", "total", "", 'the "gross" sum, <cents>')])
    root = ET.fromstring(write_er_drawio(d.document))
    (wrapper,) = root.iter("object")
    assert wrapper.get("tooltip") == 'the "gross" sum, <cents>'
    assert wrapper.get("id").endswith("-column-1-name")
