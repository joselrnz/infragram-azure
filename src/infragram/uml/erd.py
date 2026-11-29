"""Entity-relationship diagrams: a module's schema.

The system-design plugin's App LLD names the schema, its keys and its
constraints; this draws it. An entity is a table: its name over its columns,
each with its type, name and key (``PK``, ``FK``, ``UK``). A relationship is
a line whose ends carry crow's-foot marks for how many: ``one``,
``zero-or-one``, ``one-or-more``, ``zero-or-more``.

::

    from infragram.uml import ERDiagram

    with ERDiagram("Orders schema", "What the orders module owns.") as d:
        customer = d.entity("customer", [("uuid", "id", "PK"), ("text", "email", "UK")])
        order = d.entity("order", [("uuid", "id", "PK"), ("uuid", "customer_id", "FK")])
        customer.relates(order, "places", ends=("one", "zero-or-more"))

Mermaid ``erDiagram`` is written and read back (``||--o{`` and the rest).
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from . import common as c

__all__ = [
    "CARDINALITIES",
    "Column",
    "Entity",
    "ERDiagram",
    "ERDocument",
    "Relationship",
    "latest_er_diagram",
    "read_er_mermaid",
    "render_er_svg",
    "write_er_mermaid",
]

CARDINALITIES = ("one", "zero-or-one", "one-or-more", "zero-or-more")
Cardinality = Literal["one", "zero-or-one", "one-or-more", "zero-or-more"]
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class Column(BaseModel):
    model_config = {"extra": "forbid"}

    type: str
    name: str
    #: ``PK``, ``FK``, ``UK`` or several (``PK, FK``); empty for a plain column.
    key: str = ""
    comment: str = ""

    @field_validator("type")
    @classmethod
    def _tight_type(cls, value: str) -> str:
        # numeric(10, 2) and numeric(10,2) are one type
        return re.sub(r"\s*([(),])\s*", r"\1", " ".join(value.split()))

    @field_validator("key")
    @classmethod
    def _keys(cls, value: str) -> str:
        keys = [k.upper() for k in re.split(r"[\s,]+", value) if k]
        wrong = [k for k in keys if k not in ("PK", "FK", "UK")]
        if wrong:
            raise ValueError(f"a column's key is PK, FK, UK or several of them, not {wrong[0]!r}")
        return ", ".join(dict.fromkeys(keys))


class Entity(BaseModel):
    model_config = {"extra": "forbid"}

    name: str
    columns: list[Column] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _valid(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError(f"an entity name is letters, digits, _ and - ({value!r})")
        return value


class Relationship(BaseModel):
    model_config = {"extra": "forbid"}

    left: str
    right: str
    #: How many of ``left`` per ``right`` (at the left end), and of ``right``
    #: per ``left`` (at the right end).
    left_end: Cardinality = "one"
    right_end: Cardinality = "zero-or-more"
    label: str = ""
    #: A dashed line: the right side's key does not include the left's.
    weak: bool = False


class ERDocument(BaseModel):
    """One entity-relationship diagram, as a ``.erd.json`` file keeps it."""

    model_config = {"extra": "forbid"}

    schema_version: Literal[1] = 1
    kind: Literal["erd"] = "erd"
    slug: str
    title: str
    description: str = ""
    entities: list[Entity] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)

    @field_validator("slug")
    @classmethod
    def _valid_slug(cls, value: str) -> str:
        if not _SLUG.match(value):
            raise ValueError("slug must contain lowercase letters, numbers, and hyphens")
        return value

    def check(self) -> list[str]:
        known = {e.name for e in self.entities}
        problems = ["two entities share a name"] if len(known) != len(self.entities) else []
        for r in self.relationships:
            problems += [
                f"{r.label or 'a relationship'} names no entity {end!r}"
                for end in (r.left, r.right)
                if end not in known
            ]
        return problems


# -- writing one --------------------------------------------------------------

_LATEST: list[ERDiagram] = []


def latest_er_diagram() -> ERDiagram | None:
    return _LATEST[-1] if _LATEST else None


class _Handle:
    def __init__(self, diagram: ERDiagram, entity: Entity) -> None:
        self.diagram, self.entity = diagram, entity

    def relates(
        self,
        other: _Handle,
        label: str = "",
        *,
        ends: tuple[str, str] = ("one", "zero-or-more"),
        weak: bool = False,
    ) -> _Handle:
        """A relationship from this entity to ``other``: ``ends`` says how
        many of this one per ``other`` and how many of ``other`` per this one."""
        for end in ends:
            if end not in CARDINALITIES:
                raise ValueError(f"an end is one of {', '.join(CARDINALITIES)}, not {end!r}")
        self.diagram.document.relationships.append(
            Relationship(
                left=self.entity.name,
                right=other.entity.name,
                left_end=ends[0],
                right_end=ends[1],
                label=label,
                weak=weak,
            )
        )
        return self


class ERDiagram:
    """An entity-relationship diagram being written; see the module."""

    def __init__(self, title: str, description: str = "", *, slug: str | None = None) -> None:
        self.document = ERDocument(
            slug=slug or re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-") or "erd",
            title=title,
            description=description,
        )

    def __enter__(self) -> ERDiagram:
        return self

    def __exit__(self, *exc: object) -> Literal[False]:
        _LATEST.append(self)
        return False

    def entity(self, name: str, columns: list[tuple[str, ...]] | None = None) -> _Handle:
        """A table and its columns, each ``(type, name)`` or ``(type, name, key)``
        or ``(type, name, key, comment)``."""
        made = []
        for column in columns or []:
            if not 2 <= len(column) <= 4:
                raise ValueError(
                    f"{name}: a column is (type, name[, key[, comment]]), not {column!r}"
                )
            parts = list(column) + [""] * (4 - len(column))
            made.append(Column(type=parts[0], name=parts[1], key=parts[2], comment=parts[3]))
        entity = Entity(name=name, columns=made)
        self.document.entities.append(entity)
        return _Handle(self, entity)


# -- drawing one --------------------------------------------------------------

_ROW_H, _HEAD_H, _PAD = 22.0, 30.0, 10.0


def _columns_width(e: Entity) -> tuple[float, float, float]:
    types = max((c.width(col.type, 11) for col in e.columns), default=0)
    names = max((c.width(col.name, 11.5) for col in e.columns), default=0)
    keys = max((c.width(col.key, 10) for col in e.columns), default=0)
    return types, names, keys


def _entity_size(e: Entity) -> tuple[float, float]:
    types, names, keys = _columns_width(e)
    w = max(160, c.width(e.name, 13) * 1.05 + 2 * _PAD, types + names + keys + 4 * _PAD + 8)
    return w, _HEAD_H + max(1, len(e.columns)) * _ROW_H + 4


def er_layout(doc: ERDocument) -> tuple[dict[str, c.Box], list[c.Link]]:
    """Each table's box (sized, not yet placed) and the links that rank them."""
    problems = doc.check()
    if problems:
        raise ValueError("; ".join(problems))
    boxes = {e.name: c.Box(e.name, *_entity_size(e)) for e in doc.entities}
    links = []
    for r in doc.relationships:
        many_left = r.left_end in ("one-or-more", "zero-or-more")
        many_right = r.right_end in ("one-or-more", "zero-or-more")
        # the "one" side above the "many": a customer above its orders
        upper, lower = (r.right, r.left) if many_left and not many_right else (r.left, r.right)
        links.append(c.Link(upper, lower))
    return boxes, links


def render_er_svg(doc: ERDocument, *, title_block: bool = True) -> str:
    """The schema as a standalone SVG, its faces embedded."""
    boxes, links = er_layout(doc)
    probe = list(boxes.values())
    wide, _ = c.layered(probe, links, 0)

    def draw(top: float) -> tuple[list[str], float]:
        _, bottom = c.layered(probe, links, top)
        out: list[str] = []
        for r in doc.relationships:
            out += _relationship(r, boxes)
        for e in doc.entities:
            out += _entity(e, boxes[e.name])
        return out, bottom

    legend = [
        (c.line_swatch("", "one"), "exactly one"),
        (c.line_swatch("", "zero-or-one"), "zero or one"),
        (c.line_swatch("", "one-or-more"), "one or more"),
        (c.line_swatch("", "zero-or-more"), "zero or more"),
    ]
    if any(r.weak for r in doc.relationships):
        legend.append((c.line_swatch("6 4", None), "key does not include the other's"))
    return c.page(
        doc.title, doc.description, wide, draw, title_block=title_block, legend=legend, kind="erd"
    )


def _relationship(r: Relationship, boxes: dict[str, c.Box]) -> list[str]:
    a, b = boxes[r.left], boxes[r.right]
    points = c.route(a, b, boxes.values())
    out = [
        f'<g data-relationship="{r.left_end}:{r.right_end}">',
        c.polyline(points, "6 4" if r.weak else ""),
        c.end_mark(r.left_end, points[0], points[1]),
        c.end_mark(r.right_end, points[-1], points[-2]),
    ]
    if r.label:
        mx, my = c.label_point(points)
        my += 4
        out += [
            c.ground(mx, my, r.label, 11),
            c.text(mx, my, r.label, 11, ink=c.MUTED, anchor="middle"),
        ]
    out.append("</g>")
    return out


def _entity(e: Entity, b: c.Box) -> list[str]:
    types, names, _ = _columns_width(e)
    out = [
        f'<g data-entity="{e.name}">',
        f'<rect x="{b.x:g}" y="{b.y:g}" width="{b.w:g}" height="{b.h:g}" rx="4" fill="{c.PAPER}" '
        f'stroke="{c.BORDER}" stroke-width="1"/>',
        f'<path d="M{b.x:g},{b.y + _HEAD_H:g} V{b.y + 4:g} Q{b.x:g},{b.y:g} {b.x + 4:g},{b.y:g} '
        f'H{b.x + b.w - 4:g} Q{b.x + b.w:g},{b.y:g} {b.x + b.w:g},{b.y + 4:g} V{b.y + _HEAD_H:g} Z" '
        f'fill="{c.CARD}" stroke="{c.BORDER}" stroke-width="1"/>',
        c.text(b.cx, b.y + 20, e.name, 13, weight=600, anchor="middle"),
    ]
    y = b.y + _HEAD_H
    for index, col in enumerate(e.columns):
        if index:
            out.append(
                f'<line x1="{b.x + 1:g}" y1="{y:g}" x2="{b.x + b.w - 1:g}" y2="{y:g}" '
                f'stroke="#e3e6ea" stroke-width="1"/>'
            )
        base = y + 15
        out.append(c.text(b.x + _PAD, base, col.type, 11, ink=c.MUTED, mono=True))
        out.append(
            c.text(
                b.x + 2 * _PAD + types, base, col.name, 11.5, weight=600 if "PK" in col.key else 400
            )
        )
        if col.key:
            out.append(
                c.text(b.x + b.w - _PAD, base, col.key, 10, ink=c.QUIET, weight=600, anchor="end")
            )
        y += _ROW_H
    out.append("</g>")
    return out


# -- Mermaid ------------------------------------------------------------------

_LEFT = {"one": "||", "zero-or-one": "|o", "one-or-more": "}|", "zero-or-more": "}o"}
_RIGHT = {"one": "||", "zero-or-one": "o|", "one-or-more": "|{", "zero-or-more": "o{"}


def write_er_mermaid(doc: ERDocument) -> str:
    """The schema as Mermaid ``erDiagram`` source."""
    title = doc.title.replace('"', "'")
    lines = ["---", f'title: "{title}"', "---", "erDiagram"]
    for e in doc.entities:
        lines.append(f"  {e.name} {{")
        exact: list[str] = []
        for col in e.columns:
            key = f" {col.key.replace(' ', '')}" if col.key else ""
            # a Mermaid comment is a string with no way to write a double quote
            comment = f' "{col.comment.replace(chr(34), chr(39))}"' if col.comment else ""
            # Mermaid's type is one word of letters, digits, _ - [ ] ( )
            written = re.sub(r"[^A-Za-z0-9_\-\[\]()]", "_", col.type)
            if written != col.type:  # infragram reads the type it stood for back
                exact.append(f"  %% infragram-type {e.name} {col.name} {col.type}")
            lines.append(f"    {written} {col.name}{key}{comment}")
        lines.append("  }")
        lines += exact
    for r in doc.relationships:
        line = "--" if not r.weak else ".."
        label = r.label.replace('"', "'")  # Mermaid needs a label: "" when there is none
        lines.append(
            f'  {r.left} {_LEFT[r.left_end]}{line}{_RIGHT[r.right_end]} {r.right} : "{label}"'
        )
    return "\n".join(lines) + "\n"


_REL = re.compile(
    r"^([\w-]+)\s+(\|\||\|o|o\||\}\||\}o|\|\{|o\{)(--|\.\.)(\|\||o\||\|o|\|\{|o\{|\}\||\}o)\s+([\w-]+)\s*:\s*(.+)$"
)
_LEFT_READ = {
    "||": "one",
    "|o": "zero-or-one",
    "o|": "zero-or-one",
    "}|": "one-or-more",
    "}o": "zero-or-more",
    "|{": "one-or-more",
    "o{": "zero-or-more",
}


def read_er_mermaid(text: str, *, slug: str = "erd") -> ERDocument:
    """A Mermaid ``erDiagram`` as a schema."""
    title = ""
    body = text.replace("\r\n", "\n").split("\n")
    if body and body[0].strip() == "---":
        end = next((i for i in range(1, len(body)) if body[i].strip() == "---"), 0)
        for line in body[1:end]:
            if line.strip().startswith("title:"):
                title = line.split(":", 1)[1].strip().strip('"').strip("'")
        body = body[end + 1 :]
    exact = {
        (entity, column): kind
        for entity, column, kind in re.findall(
            r"^\s*%%\s*infragram-type\s+(\S+)\s+(\S+)\s+(.+?)\s*$", "\n".join(body), re.M
        )
    }
    lines = [line.strip() for line in body if line.strip() and not line.strip().startswith("%%")]
    if not lines or lines[0] != "erDiagram":
        raise ValueError("not a Mermaid erDiagram (it should start with `erDiagram`)")
    doc = ERDocument(slug=slug, title=title or "Schema")
    known: dict[str, Entity] = {}

    def meet(name: str) -> Entity:
        if name not in known:
            known[name] = Entity(name=name)
            doc.entities.append(known[name])
        return known[name]

    inside: Entity | None = None
    for number, line in enumerate(lines[1:], start=2):
        if inside is not None:
            if line == "}":
                inside = None
                continue
            found = re.match(
                r'^(\S+)\s+(\S+)(?:\s+((?i:PK|FK|UK)(?:\s*,\s*(?i:PK|FK|UK))*))?(?:\s+"([^"]*)")?$',
                line,
            )
            if not found:
                raise ValueError(f"line {number}: cannot read the column {line!r}")
            kind, name, key, comment = found.groups()
            inside.columns.append(
                Column(
                    type=exact.get((inside.name, name), kind),
                    name=name,
                    key=key or "",
                    comment=comment or "",
                )
            )
            continue
        opened = re.match(r"^([\w-]+)\s*\{$", line)
        if opened:
            inside = meet(opened.group(1))
            continue
        found = _REL.match(line)
        if found:
            left, left_mark, joint, right_mark, right, label = found.groups()
            meet(left), meet(right)
            doc.relationships.append(
                Relationship(
                    left=left,
                    right=right,
                    left_end=_LEFT_READ[left_mark],
                    right_end=_LEFT_READ[right_mark],
                    label=label.strip().strip('"'),
                    weak=joint == "..",
                )
            )
            continue
        if re.match(r"^[\w-]+$", line):
            meet(line)
            continue
        raise ValueError(f"line {number}: cannot read {line!r}")
    return doc
