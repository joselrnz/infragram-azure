"""Class diagrams: the system-design plugin's low-level class view.

How one module is built: its use cases, the ports they depend on and the
adapters that implement them. A class is a box with its name (and a
stereotype such as «interface» above it), its attributes and its methods in
compartments; a relation is a line whose end says what it means:

======================  ===========================  ======================
relation                line                         end at the target
======================  ===========================  ======================
``depends``             dashed                       open arrow
``uses`` (association)  solid                        open arrow
``extends``             solid                        hollow triangle
``implements``          dashed                       hollow triangle
``owns`` (composition)  solid                        filled diamond at source
``has`` (aggregation)   solid                        hollow diamond at source
======================  ===========================  ======================

::

    from infragram.uml import ClassDiagram

    with ClassDiagram("Place an order", "The use case and its ports.") as d:
        use_case = d.cls("PlaceOrderUseCase", methods=["+execute(cmd: PlaceOrderCommand) OrderId"])
        repo = d.interface("OrderRepository", methods=["+save(order: Order)"])
        adapter = d.cls("PostgresOrderRepository")
        use_case.depends(repo)
        adapter.implements(repo)

Mermaid ``classDiagram`` is written and read back.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from . import common as c

__all__ = [
    "RELATIONS",
    "ClassBox",
    "ClassDiagram",
    "ClassDocument",
    "Relation",
    "latest_class_diagram",
    "read_class_mermaid",
    "render_class_svg",
    "write_class_mermaid",
]

RELATIONS = ("depends", "uses", "extends", "implements", "owns", "has")
_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class ClassBox(BaseModel):
    model_config = {"extra": "forbid"}

    id: str
    name: str
    stereotype: str = ""
    attributes: list[str] = Field(default_factory=list)
    methods: list[str] = Field(default_factory=list)
    #: Its quadrant of the system-design 2x2, drawn small under the name.
    quadrant: str = ""

    @field_validator("id")
    @classmethod
    def _valid(cls, value: str) -> str:
        if not _ID.match(value):
            raise ValueError(f"a class id is letters, digits and _ ({value!r})")
        return value


class Relation(BaseModel):
    model_config = {"extra": "forbid"}

    source: str
    target: str
    kind: Literal["depends", "uses", "extends", "implements", "owns", "has"]
    label: str = ""


class ClassDocument(BaseModel):
    """One class diagram, as a ``.classes.json`` file keeps it."""

    model_config = {"extra": "forbid"}

    schema_version: Literal[1] = 1
    kind: Literal["classes"] = "classes"
    slug: str
    title: str
    description: str = ""
    classes: list[ClassBox] = Field(default_factory=list)
    relations: list[Relation] = Field(default_factory=list)

    @field_validator("slug")
    @classmethod
    def _valid_slug(cls, value: str) -> str:
        if not _SLUG.match(value):
            raise ValueError("slug must contain lowercase letters, numbers, and hyphens")
        return value

    def check(self) -> list[str]:
        known = {k.id for k in self.classes}
        problems = ["two classes share an id"] if len(known) != len(self.classes) else []
        for r in self.relations:
            problems += [
                f"{r.kind} names no class {end!r}"
                for end in (r.source, r.target)
                if end not in known
            ]
        return problems


# -- writing one --------------------------------------------------------------

_LATEST: list[ClassDiagram] = []


def latest_class_diagram() -> ClassDiagram | None:
    return _LATEST[-1] if _LATEST else None


class _Handle:
    """A class as the file holds it: ``a.depends(b)``."""

    def __init__(self, diagram: ClassDiagram, box: ClassBox) -> None:
        self.diagram, self.box = diagram, box

    @property
    def id(self) -> str:
        return self.box.id

    def _relate(self, kind: str, other: _Handle, label: str) -> _Handle:
        self.diagram.document.relations.append(
            Relation(source=self.id, target=other.id, kind=kind, label=label)
        )
        return self

    def depends(self, other: _Handle, label: str = "") -> _Handle:
        """Uses ``other`` without keeping it: a dashed line, an open arrow."""
        return self._relate("depends", other, label)

    def uses(self, other: _Handle, label: str = "") -> _Handle:
        """Keeps a reference to ``other``: a solid line, an open arrow."""
        return self._relate("uses", other, label)

    def extends(self, other: _Handle, label: str = "") -> _Handle:
        """Inherits from ``other``: a solid line, a hollow triangle."""
        return self._relate("extends", other, label)

    def implements(self, other: _Handle, label: str = "") -> _Handle:
        """Implements the interface ``other``: a dashed line, a hollow triangle."""
        return self._relate("implements", other, label)

    def owns(self, other: _Handle, label: str = "") -> _Handle:
        """Is made of ``other``, which lives and dies with it: a filled diamond."""
        return self._relate("owns", other, label)

    def has(self, other: _Handle, label: str = "") -> _Handle:
        """Holds ``other``, which lives on its own: a hollow diamond."""
        return self._relate("has", other, label)


class ClassDiagram:
    """A class diagram being written; see the module."""

    def __init__(self, title: str, description: str = "", *, slug: str | None = None) -> None:
        self.document = ClassDocument(
            slug=slug or re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-") or "classes",
            title=title,
            description=description,
        )

    def __enter__(self) -> ClassDiagram:
        return self

    def __exit__(self, *exc: object) -> Literal[False]:
        _LATEST.append(self)
        return False

    def cls(
        self,
        name: str,
        *,
        attributes: list[str] | None = None,
        methods: list[str] | None = None,
        stereotype: str = "",
        quadrant: str = "",
    ) -> _Handle:
        """A class, with its attributes (``-id: OrderId``) and methods
        (``+execute(cmd) OrderId``) written as a reader expects them."""
        from ..nodes._base import _quadrant

        # an id Mermaid and the model take: ASCII, not led by a digit ("2FA", "Café")
        base = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_") or "C"
        if base[0].isdigit():
            base = f"C_{base}"
        taken = {k.id for k in self.document.classes}
        cid, n = base, 2
        while cid in taken:
            cid, n = f"{base}_{n}", n + 1
        box = ClassBox(
            id=cid,
            name=name,
            stereotype=stereotype,
            attributes=list(attributes or []),
            methods=list(methods or []),
            quadrant=_quadrant(name, quadrant) if quadrant else "",
        )
        self.document.classes.append(box)
        return _Handle(self, box)

    def interface(self, name: str, **given) -> _Handle:
        """A class with the «interface» stereotype: a port."""
        return self.cls(name, stereotype="interface", **given)


# -- drawing one --------------------------------------------------------------

_NAME, _ROW, _PAD = 13.0, 11.0, 12.0


#: How wide a code character sets in the mono face, in em.
_MONO = 0.62


def _head_height(k: ClassBox) -> float:
    """The name block's height, as :func:`_class` draws it."""
    return 6 + (12 if k.stereotype else 0) + 17 + (12 if k.quadrant else 0) + 9


def _compartment_height(rows: list[str]) -> float:
    """One compartment's height, as :func:`_class` draws it."""
    return (_PAD - 2) + 16 * len(rows) + (_PAD - 8 if rows else 2)


def _box_size(k: ClassBox) -> tuple[float, float]:
    rows = k.attributes + k.methods
    w = max(
        c.width(k.name, _NAME) * 1.05,
        c.width(f"«{k.stereotype}»", 10) if k.stereotype else 0,
        max((len(r) * _ROW * _MONO for r in rows), default=0),
        c.width(k.quadrant, 9),
    )
    h = _head_height(k) + _compartment_height(k.attributes) + _compartment_height(k.methods) + 2
    return max(150, w + 2 * _PAD), h


_ENDS = {
    "depends": ("6 4", "arrow", None),
    "uses": ("", "arrow", None),
    "extends": ("", "triangle", None),
    "implements": ("6 4", "triangle", None),
    "owns": ("", None, "diamond"),
    "has": ("", None, "diamond-hollow"),
}


def class_layout(doc: ClassDocument) -> tuple[dict[str, c.Box], list[c.Link]]:
    """Each class's box (sized, not yet placed) and the links that rank them;
    :func:`infragram.uml.common.layered` places them."""
    problems = doc.check()
    if problems:
        raise ValueError("; ".join(problems))
    boxes = {k.id: c.Box(k.id, *_box_size(k)) for k in doc.classes}
    links = []
    for r in doc.relations:
        # a parent above its children, a user above what it uses
        upper, lower = (
            (r.target, r.source) if r.kind in ("extends", "implements") else (r.source, r.target)
        )
        links.append(c.Link(upper, lower))
    return boxes, links


def render_class_svg(doc: ClassDocument, *, title_block: bool = True) -> str:
    """The class diagram as a standalone SVG, its faces embedded."""
    boxes, links = class_layout(doc)
    probe = list(boxes.values())
    wide, _ = c.layered(probe, links, 0)

    def draw(top: float) -> tuple[list[str], float]:
        _, bottom = c.layered(probe, links, top)
        out: list[str] = []
        for r in doc.relations:
            out += _relation(r, boxes)
        for k in doc.classes:
            out += _class(k, boxes[k.id])
        return out, bottom

    used = {r.kind for r in doc.relations}
    legend = [
        (c.line_swatch(dash, end, start), words)
        for kind, (dash, end, start), words in (
            ("depends", _ENDS["depends"], "depends on"),
            ("uses", _ENDS["uses"], "uses"),
            ("extends", _ENDS["extends"], "extends"),
            ("implements", _ENDS["implements"], "implements"),
            ("owns", _ENDS["owns"], "owns, made of"),
            ("has", _ENDS["has"], "has, holds"),
        )
        if kind in used
    ]
    return c.page(
        doc.title,
        doc.description,
        wide,
        draw,
        title_block=title_block,
        legend=legend,
        kind="classes",
    )


def _relation(r: Relation, boxes: dict[str, c.Box]) -> list[str]:
    a, b = boxes[r.source], boxes[r.target]
    points = c.route(a, b, boxes.values())
    dash, target_end, source_end = _ENDS[r.kind]
    out = [f'<g data-relation="{r.kind}">', c.polyline(points, dash)]
    if target_end:
        out.append(c.end_mark(target_end, points[-1], points[-2]))
    if source_end:
        out.append(c.end_mark(source_end, points[0], points[1]))
    if r.label:
        mx, my = c.label_point(points)
        my += 4
        out += [
            c.ground(mx, my, r.label, 11),
            c.text(mx, my, r.label, 11, ink=c.MUTED, anchor="middle"),
        ]
    out.append("</g>")
    return out


def _class(k: ClassBox, b: c.Box) -> list[str]:
    out = [
        f'<g data-class="{k.id}">',
        f'<rect x="{b.x:g}" y="{b.y:g}" width="{b.w:g}" height="{b.h:g}" rx="4" fill="{c.CARD}" '
        f'stroke="{c.BORDER}" stroke-width="1"/>',
    ]
    y = b.y + 6
    if k.stereotype:
        y += 12
        out.append(c.text(b.cx, y, f"«{k.stereotype}»", 10, ink=c.MUTED, anchor="middle"))
    y += 17
    out.append(
        c.text(
            b.cx, y, k.name, _NAME, weight=600, anchor="middle", italic=k.stereotype == "interface"
        )
    )
    if k.quadrant:
        y += 12
        out.append(c.text(b.cx, y, k.quadrant, 9, ink=c.QUIET, weight=600, anchor="middle"))
    y += 9
    for rows in (k.attributes, k.methods):
        out.append(
            f'<line x1="{b.x:g}" y1="{y:g}" x2="{b.x + b.w:g}" y2="{y:g}" stroke="{c.BORDER}" stroke-width="1"/>'
        )
        y += _PAD - 2
        for row in rows:
            y += 13
            out.append(c.text(b.x + _PAD, y, row, _ROW, mono=True))
            y += 3
        y += _PAD - 8 if rows else 2
    out.append("</g>")
    return out


# -- Mermaid ------------------------------------------------------------------

_ARROWS = {
    "extends": "<|--",
    "implements": "<|..",
    "uses": "-->",
    "depends": "..>",
    "owns": "*--",
    "has": "o--",
}


def write_class_mermaid(doc: ClassDocument) -> str:
    """The class diagram as Mermaid ``classDiagram`` source."""
    title = doc.title.replace('"', "'")
    lines = ["---", f'title: "{title}"', "---", "classDiagram"]
    for k in doc.classes:
        name = k.name.replace("#", "#35;").replace('"', "#quot;")
        label = f'["{name}"]' if k.name != k.id else ""
        lines.append(f"  class {k.id}{label} {{")
        if k.stereotype:
            lines.append(f"    <<{k.stereotype}>>")
        lines += [f"    {row}" for row in k.attributes + k.methods]
        lines.append("  }")
        if k.quadrant:
            lines.append(f"  %% infragram-quadrant {k.id} {k.quadrant}")
    for r in doc.relations:
        label = f" : {r.label}" if r.label else ""
        if r.kind in ("extends", "implements"):  # Mermaid writes the parent first
            lines.append(f"  {r.target} {_ARROWS[r.kind]} {r.source}{label}")
        else:
            lines.append(f"  {r.source} {_ARROWS[r.kind]} {r.target}{label}")
    return "\n".join(lines) + "\n"


_REL = re.compile(
    r'^(\w+)\s*(?:"[^"]*"\s*)?(<\|--|<\|\.\.|--\|>|\.\.\|>|\*--|--\*|o--|--o|-->|<--|\.\.>|<\.\.|--|\.\.)'
    r'\s*(?:"[^"]*"\s*)?(\w+)\s*(?::\s*(.*))?$'
)


def read_class_mermaid(text: str, *, slug: str = "classes") -> ClassDocument:
    """A Mermaid ``classDiagram`` as a class diagram."""
    title = ""
    body = text.replace("\r\n", "\n").split("\n")
    if body and body[0].strip() == "---":
        end = next((i for i in range(1, len(body)) if body[i].strip() == "---"), 0)
        for line in body[1:end]:
            if line.strip().startswith("title:"):
                title = line.split(":", 1)[1].strip().strip('"').strip("'")
        body = body[end + 1 :]
    quadrants = dict(
        re.findall(r"^\s*%%\s*infragram-quadrant\s+(\w+)\s+(.+?)\s*$", "\n".join(body), re.M)
    )
    lines = [line.strip() for line in body if line.strip() and not line.strip().startswith("%%")]
    if not lines or lines[0] != "classDiagram":
        raise ValueError("not a Mermaid classDiagram (it should start with `classDiagram`)")
    doc = ClassDocument(slug=slug, title=title or "Classes")
    known: dict[str, ClassBox] = {}

    def meet(cid: str, name: str = "") -> ClassBox:
        if cid not in known:
            known[cid] = ClassBox(id=cid, name=name or cid)
            doc.classes.append(known[cid])
        elif name:
            known[cid].name = name
        return known[cid]

    inside: ClassBox | None = None
    for number, line in enumerate(lines[1:], start=2):
        if inside is not None:
            if line == "}":
                inside = None
            elif line.startswith("<<") and line.endswith(">>"):
                inside.stereotype = line[2:-2].strip()
            elif "(" in line:
                inside.methods.append(line)
            else:
                inside.attributes.append(line)
            continue
        opened = re.match(r'^class\s+(\w+)(?:\["([^"]*)"\])?\s*(\{)?\s*$', line)
        if opened:
            name = (opened.group(2) or "").replace("#quot;", '"').replace("#35;", "#")
            box = meet(opened.group(1), name)
            inside = box if opened.group(3) else None
            continue
        stereo = re.match(r"^<<(.+)>>\s+(\w+)$", line)
        if stereo:
            meet(stereo.group(2)).stereotype = stereo.group(1).strip()
            continue
        member = re.match(r"^(\w+)\s*:\s*(.+)$", line)
        if member and not _REL.match(line):
            row = member.group(2).strip()
            box = meet(member.group(1))
            (box.methods if "(" in row else box.attributes).append(row)
            continue
        found = _REL.match(line)
        if found:
            left, arrow, right, label = found.groups()
            meet(left), meet(right)
            kind, source, target = _arrow(arrow, left, right)
            doc.relations.append(
                Relation(source=source, target=target, kind=kind, label=(label or "").strip())
            )
            continue
        if line.startswith(
            (
                "direction ",
                "note",
                "namespace",
                "}",
                "classDef",
                "style",
                "cssClass",
                "click",
                "link",
                "callback",
            )
        ):
            continue
        raise ValueError(f"line {number}: cannot read {line!r}")
    for cid, quadrant in quadrants.items():
        if cid in known:
            known[cid].quadrant = quadrant
    return doc


def _arrow(arrow: str, left: str, right: str) -> tuple[str, str, str]:
    """A Mermaid relation's kind and its (source, target) in this model's sense."""
    table = {
        "<|--": ("extends", right, left),
        "--|>": ("extends", left, right),
        "<|..": ("implements", right, left),
        "..|>": ("implements", left, right),
        "*--": ("owns", left, right),
        "--*": ("owns", right, left),
        "o--": ("has", left, right),
        "--o": ("has", right, left),
        "-->": ("uses", left, right),
        "<--": ("uses", right, left),
        "..>": ("depends", left, right),
        "<..": ("depends", right, left),
        "--": ("uses", left, right),
        "..": ("depends", left, right),
    }
    return table[arrow]
