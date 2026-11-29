"""Class diagrams and entity-relationship diagrams: the system-design
plugin's low-level class view and a module's schema.

Classes with stereotypes, attributes and methods; six relations each with
the line and end a reader expects; tables with typed, keyed columns and
crow's-foot ends; drawn in the house look with a legend of what the picture
uses; written to Mermaid and read back as the same diagram; exported by
``infragram classes`` and ``infragram erd``.
"""

from __future__ import annotations

import json
import re
import runpy
from pathlib import Path

import pytest

from infragram.cli.user.uml import classes_main, erd_main
from infragram.uml import (
    ClassDiagram,
    ClassDocument,
    ERDiagram,
    ERDocument,
    read_class_mermaid,
    read_er_mermaid,
    render_class_svg,
    render_er_svg,
    write_class_mermaid,
    write_er_mermaid,
)
from infragram.uml.common import Box, Link, _crosses, layered, route

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())
EXAMPLES = ROOT / "examples"


def _classes() -> ClassDocument:
    with ClassDiagram("Orders", "The use case and its ports.", slug="orders") as d:
        use_case = d.cls("PlaceOrderUseCase", methods=["+execute(cmd) OrderId"], quadrant="app lld")
        repo = d.interface("OrderRepository", methods=["+save(order: Order)"])
        adapter = d.cls("PostgresOrderRepository")
        order = d.cls("Order", attributes=["-id: OrderId"], methods=["+total() Money"])
        line = d.cls("OrderLine")
        base = d.cls("Entity")
        catalog = d.cls("Catalog")
        use_case.depends(repo)
        adapter.implements(repo)
        use_case.uses(order, "creates")
        order.owns(line, "1..*")
        order.extends(base)
        catalog.has(line)
    return d.document


def test_a_class_diagram_keeps_classes_and_relations() -> None:
    doc = _classes()
    assert doc.classes[0].quadrant == "App LLD"
    assert doc.classes[1].stereotype == "interface"
    assert [r.kind for r in doc.relations] == [
        "depends",
        "implements",
        "uses",
        "owns",
        "extends",
        "has",
    ]
    assert doc.check() == []
    assert ClassDocument.model_validate_json(doc.model_dump_json()) == doc


def test_the_class_picture_draws_each_relation_with_its_end() -> None:
    svg = render_class_svg(_classes())
    assert svg.startswith("<svg") and "@font-face" in svg
    assert svg.count("data-class=") == 7
    groups = dict(re.findall(r'<g data-relation="(\w+)">(.*?)</g>', svg, re.S))
    assert (
        'stroke-dasharray="6 4"' in groups["depends"]
        and 'stroke-dasharray="6 4"' in groups["implements"]
    )
    assert "stroke-dasharray" not in groups["extends"].split("/>")[0]
    assert 'fill="#ffffff"' in groups["extends"]  # the hollow triangle
    assert re.search(r'Z" fill="#5b6b82"', groups["owns"])  # the filled diamond
    assert "«interface»" in svg and 'font-style="italic"' in svg
    legend = svg[svg.index("data-legend-strip") :]
    for words in ("depends on", "uses", "extends", "implements", "owns, made of", "has, holds"):
        assert words in legend


def test_every_class_box_holds_its_rows() -> None:
    svg = render_class_svg(_classes())
    for cid, body in re.findall(r'<g data-class="(\w+)">(.*?)</g>', svg, re.S):
        rect = re.search(r'<rect x="[\d.]+" y="([\d.]+)" width="[\d.]+" height="([\d.]+)"', body)
        bottom = float(rect.group(1)) + float(rect.group(2))
        lowest = max(float(y) for y in re.findall(r'<text [^>]*y="([\d.]+)"', body))
        assert lowest < bottom, cid


def test_class_mermaid_round_trip() -> None:
    doc = _classes()
    text = write_class_mermaid(doc)
    assert "classDiagram" in text and "<<interface>>" in text
    assert "OrderRepository <|.. PostgresOrderRepository" in text
    assert "Entity <|-- Order" in text and "Order *-- OrderLine : 1..*" in text
    back = read_class_mermaid(text, slug="orders")
    assert [(k.id, k.stereotype, k.attributes, k.methods, k.quadrant) for k in back.classes] == [
        (k.id, k.stereotype, k.attributes, k.methods, k.quadrant) for k in doc.classes
    ]
    assert [(r.source, r.target, r.kind, r.label) for r in back.relations] == [
        (r.source, r.target, r.kind, r.label) for r in doc.relations
    ]


def test_class_mermaid_written_elsewhere_reads() -> None:
    doc = read_class_mermaid(
        """classDiagram
    direction LR
    class Animal
    <<abstract>> Animal
    Animal : +int age
    Animal : +isMammal() bool
    Duck --|> Animal
    Zoo o-- Animal : keeps
    Zoo ..> Ticket
    """
    )
    animal = next(k for k in doc.classes if k.id == "Animal")
    assert animal.stereotype == "abstract"
    assert animal.attributes == ["+int age"] and animal.methods == ["+isMammal() bool"]
    kinds = {(r.source, r.target): r.kind for r in doc.relations}
    assert kinds == {
        ("Duck", "Animal"): "extends",
        ("Zoo", "Animal"): "has",
        ("Zoo", "Ticket"): "depends",
    }
    with pytest.raises(ValueError, match="not a Mermaid classDiagram"):
        read_class_mermaid("erDiagram\n")


def _schema() -> ERDocument:
    with ERDiagram("Orders schema", "What the module owns.", slug="schema") as d:
        customer = d.entity("customer", [("uuid", "id", "PK"), ("text", "email", "UK")])
        order = d.entity(
            "order", [("uuid", "id", "PK"), ("uuid", "customer_id", "FK", "who placed it")]
        )
        outbox = d.entity("outbox_event", [("bigserial", "id", "PK")])
        customer.relates(order, "places", ends=("one", "zero-or-more"))
        order.relates(outbox, "announced by", ends=("one", "one-or-more"), weak=True)
        d.entity("audit")
    return d.document


def test_a_schema_keeps_columns_keys_and_ends() -> None:
    doc = _schema()
    assert (
        doc.entities[1].columns[1].key == "FK"
        and doc.entities[1].columns[1].comment == "who placed it"
    )
    assert doc.relationships[1].weak
    with pytest.raises(ValueError, match="an end is one of"):
        with ERDiagram("Bad") as d:
            a, b = d.entity("a"), d.entity("b")
            a.relates(b, ends=("one", "many"))


def test_the_schema_picture_draws_tables_and_crows_feet() -> None:
    svg = render_er_svg(_schema())
    assert svg.count("data-entity=") == 4
    assert 'data-relationship="one:zero-or-more"' in svg
    places = re.search(r'<g data-relationship="one:zero-or-more">(.*?)</g>', svg, re.S).group(1)
    assert "<circle" in places, "zero or more: a ring before the crow's foot"
    weak = re.search(r'<g data-relationship="one:one-or-more">(.*?)</g>', svg, re.S).group(1)
    assert 'stroke-dasharray="6 4"' in weak
    assert "PK" in svg and "Geist Mono" in svg
    legend = svg[svg.index("data-legend-strip") :]
    assert "zero or more" in legend and "key does not include the other&#x27;s" in legend


def test_er_mermaid_round_trip_and_other_writers() -> None:
    doc = _schema()
    text = write_er_mermaid(doc)
    assert 'customer ||--o{ order : "places"' in text
    assert 'order ||..|{ outbox_event : "announced by"' in text
    back = read_er_mermaid(text, slug="schema")
    assert [
        (e.name, [(c.type, c.name, c.key, c.comment) for c in e.columns]) for e in back.entities
    ] == [(e.name, [(c.type, c.name, c.key, c.comment) for c in e.columns]) for e in doc.entities]
    assert [(r.left, r.right, r.left_end, r.right_end, r.weak) for r in back.relationships] == [
        (r.left, r.right, r.left_end, r.right_end, r.weak) for r in doc.relationships
    ]
    other = read_er_mermaid(
        """erDiagram
    CUSTOMER }|..|{ DELIVERY-ADDRESS : has
    CUSTOMER {
        string name
        string custNumber PK, FK "the customer"
    }
    """
    )
    assert other.relationships[0].left_end == "one-or-more" and other.relationships[0].weak
    assert other.entities[0].columns[1].key == "PK, FK"


def test_the_layout_puts_what_is_above_above() -> None:
    boxes = [Box("child", 100, 40), Box("parent", 100, 40), Box("loner", 100, 40)]
    layered(boxes, [Link("parent", "child")], 0)
    rank = {b.id: b.y for b in boxes}
    assert rank["parent"] < rank["child"]
    # a cycle does not hang the layout
    layered([Box("a", 10, 10), Box("b", 10, 10)], [Link("a", "b"), Link("b", "a")], 0)


@pytest.mark.parametrize(
    ("main", "example", "suffix", "key"),
    [
        (classes_main, "system_design_classes.py", ".classes.json", "classes"),
        (erd_main, "system_design_schema.py", ".erd.json", "entities"),
    ],
)
def test_the_commands_export_each_format_and_read_their_own(
    tmp_path: Path, main, example: str, suffix: str, key: str
) -> None:
    out = tmp_path / "out"
    assert (
        main([str(EXAMPLES / example), "--formats", "svg,mermaid,json", "--output-dir", str(out)])
        == 0
    )
    slug = next(out.glob("*.svg")).stem
    assert (out / f"{slug}.svg").read_text(encoding="utf-8").startswith("<svg")
    data = json.loads((out / f"{slug}{suffix}").read_text(encoding="utf-8"))
    assert data[key]
    again = tmp_path / "again"
    assert main([str(out / f"{slug}.mmd"), "--formats", "json", "--output-dir", str(again)]) == 0
    assert main([str(out / f"{slug}{suffix}"), "--formats", "svg", "--output-dir", str(again)]) == 0
    assert main([str(EXAMPLES / example), "--formats", "gif"]) == 2


def test_the_examples_draw_the_plugins_views() -> None:
    classes = runpy.run_path(str(EXAMPLES / "system_design_classes.py"))["d"].document
    assert {k.stereotype for k in classes.classes} == {"", "interface"}
    assert sum(r.kind == "implements" for r in classes.relations) == 3
    schema = runpy.run_path(str(EXAMPLES / "system_design_schema.py"))["d"].document
    assert {e.name for e in schema.entities} >= {"order", "outbox_event"}
    assert render_class_svg(classes) and render_er_svg(schema)


def test_a_line_goes_round_a_box_in_its_way() -> None:
    top, left, right = (
        Box("top", 100, 40, 200, 0),
        Box("in", 160, 40, 220, 120),
        Box("o", 100, 40, 420, 120),
    )
    points = route(top, right, [top, left, right])
    assert not any(_crosses(p, q, left) for p, q in zip(points, points[1:], strict=False))
    alone = route(top, left, [top, left, right])
    assert len(alone) == 2  # nothing in the way: the straight line between the centres


def _boxes_and_lines(
    svg: str, box: str, line: str
) -> tuple[dict[str, Box], list[tuple[str, list]]]:
    boxes = {
        name: Box(name, float(w), float(h), float(x), float(y))
        for name, x, y, w, h in re.findall(
            rf'<g {box}="([^"]+)">\s*<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" '
            r'height="([\d.]+)"',
            svg,
        )
    }
    lines = []
    for body in re.findall(rf"<g {line}=[^>]*>(.*?)</g>", svg, re.S):
        found = re.search(r'x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"', body)
        if found:
            x1, y1, x2, y2 = map(float, found.groups())
            lines.append(((x1, y1), (x2, y2)))
        else:
            pts = re.search(r'points="([^"]+)"', body).group(1)  # type: ignore[union-attr]
            lines.append(tuple(tuple(map(float, p.split(","))) for p in pts.split()))
    return boxes, lines  # type: ignore[return-value]


@pytest.mark.parametrize(
    ("example", "render", "box", "line"),
    [
        ("system_design_classes.py", render_class_svg, "data-class", "data-relation"),
        ("system_design_schema.py", render_er_svg, "data-entity", "data-relationship"),
    ],
)
def test_no_line_in_the_examples_runs_through_a_box(example, render, box, line) -> None:
    doc = runpy.run_path(str(EXAMPLES / example))["d"].document
    boxes, lines = _boxes_and_lines(render(doc), box, line)
    assert boxes and lines
    for points in lines:
        ends = [b for b in boxes.values() if any(_touches(b, p) for p in (points[0], points[-1]))]
        for b in boxes.values():
            if b in ends:
                continue
            for p, q in zip(points, points[1:], strict=False):
                assert not _crosses(p, q, b, pad=0), f"a line runs through {b.id}"


def _touches(b: Box, p) -> bool:
    return b.x - 1 <= p[0] <= b.x + b.w + 1 and b.y - 1 <= p[1] <= b.y + b.h + 1


def test_a_class_or_table_related_to_itself_gets_a_loop() -> None:
    with ClassDiagram("Tree") as d:
        node = d.cls("Node")
        node.has(node, "children")
    svg = render_class_svg(d.document)
    points = re.search(r'data-relation="has">\s*<polyline points="([^"]+)"', svg)
    assert points and len(points.group(1).split()) == 4
    with ERDiagram("Staff") as e:
        employee = e.entity("employee", [("uuid", "id", "PK"), ("uuid", "manager_id", "FK")])
        employee.relates(employee, "manages", ends=("zero-or-one", "zero-or-more"))
    assert "<polyline" in render_er_svg(e.document)


def test_mermaid_keeps_quotes_odd_names_keys_and_types() -> None:
    with ClassDiagram("Names") as d:
        d.cls('Say "hi" #1')
        d.cls("2FA Service")
        d.cls("Café")
    assert [k.id for k in d.document.classes] == ["Say_hi_1", "C_2FA_Service", "Caf"]
    back = read_class_mermaid(write_class_mermaid(d.document))
    assert [k.name for k in back.classes] == ['Say "hi" #1', "2FA Service", "Café"]
    with ERDiagram("Money") as e:
        e.entity(
            "invoice",
            [
                ("numeric(10, 2)", "total", "", 'the "gross" sum'),
                ("double precision", "rate", "uk"),
                ("uuid", "id", "pk, fk"),
            ],
        )
        e.entity("line").relates(e.entity("tax"))
    cols = e.document.entities[0].columns
    assert [(c.type, c.key) for c in cols] == [
        ("numeric(10,2)", ""),
        ("double precision", "UK"),
        ("uuid", "PK, FK"),
    ]
    text = write_er_mermaid(e.document)
    assert ': ""' in text and "relates" not in text
    again = read_er_mermaid(text)
    assert [(c.type, c.key, c.comment) for c in again.entities[0].columns] == [
        ("numeric(10,2)", "", "the 'gross' sum"),
        ("double precision", "UK", ""),
        ("uuid", "PK, FK", ""),
    ]
    assert again.relationships[0].label == ""
    with pytest.raises(ValueError, match="PK, FK, UK"):
        e.entity("bad", [("int", "x", "primary")])
