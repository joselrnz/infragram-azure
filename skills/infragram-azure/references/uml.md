# Class diagrams and schemas

How one module is built (the system-design plugin's low-level class view)
and what it stores (its schema). Both are drawn by their own renderer in the
house look: the Inter face, quiet borders, a paper ground under every label
so no line runs through the words, a title and description above, and a
legend of what the picture uses.

## A class diagram

```python
from infragram.uml import ClassDiagram

with ClassDiagram("Orders module", "The use case and the ports it depends on.") as d:
    use_case = d.cls("PlaceOrderUseCase", methods=["+execute(cmd: PlaceOrderCommand) OrderId"],
                     quadrant="App LLD")
    repo = d.interface("OrderRepository", methods=["+save(order: Order)"])
    order = d.cls("Order", attributes=["-id: OrderId"], methods=["+total() Money"])
    line = d.cls("OrderLine")
    adapter = d.cls("PostgresOrderRepository")

    use_case.depends(repo)
    use_case.uses(order, "creates")
    order.owns(line, "1..*")
    adapter.implements(repo)
```

A class is a box: its stereotype (`«interface»`, set by `d.interface`, or
`stereotype=` on `d.cls`) above its name, its quadrant tag under it, then its
attributes and its methods in compartments, in the mono face, written as a
reader expects them (`-id: OrderId`, `+save(order: Order)`). An interface's
name is set in italics.

| Relation | Means | Line | End |
|---|---|---|---|
| `a.depends(b)` | uses `b` without keeping it | dashed | open arrow at `b` |
| `a.uses(b)` | keeps a reference to `b` | solid | open arrow at `b` |
| `a.extends(b)` | inherits from `b` | solid | hollow triangle at `b` |
| `a.implements(b)` | implements the interface `b` | dashed | hollow triangle at `b` |
| `a.owns(b)` | is made of `b`, which lives and dies with it | solid | filled diamond at `a` |
| `a.has(b)` | holds `b`, which lives on its own | solid | hollow diamond at `a` |

Each takes a label (`"creates"`, `"1..*"`), drawn at the line's middle. The
layout ranks classes top to bottom: what is used above what uses it, a parent
above its children. A line runs straight unless a box stands in its way;
then it takes the shortest clear line between the two boxes' facing edges.
A class or table related to itself (`node.has(node)`, a manager column) gets
a loop off its right side.

## A schema

```python
from infragram.uml import ERDiagram

with ERDiagram("Orders schema", "What the orders module owns.") as d:
    customer = d.entity("customer", [("uuid", "id", "PK"), ("text", "email", "UK")])
    order = d.entity("order", [("uuid", "id", "PK"), ("uuid", "customer_id", "FK")])
    outbox = d.entity("outbox_event", [("bigserial", "id", "PK"), ("uuid", "order_id", "FK")])

    customer.relates(order, "places", ends=("one", "zero-or-more"))
    order.relates(outbox, "announced by", ends=("one", "one-or-more"), weak=True)
```

An entity is a table: its name over its columns, each `(type, name)`,
`(type, name, key)` or `(type, name, key, comment)`, the key `PK`, `FK`, `UK`
or several (`"PK, FK"`); a primary-key column's name is set in bold. A
relationship's `ends` say how many of each side stand behind the other, drawn
as crow's-foot marks: `one` (two bars), `zero-or-one` (a ring and a bar),
`one-or-more` (a bar and a crow's foot), `zero-or-more` (a ring and a crow's
foot). `weak=True` draws the line dashed: the right side's key does not
include the left's. The "one" side is ranked above the "many".

## Exporting

```bash
infragram-azure classes examples/system_design_classes.py --formats svg,png,html,mermaid,drawio,json --output-dir dist
infragram-azure erd examples/system_design_schema.py --formats svg,png,html,mermaid,drawio,json --output-dir dist
```

`--formats` takes `svg`, `png` (drawn from the SVG at `--scale`, 1 to 4,
default 2), `html` (a page to look at it, below), `mermaid` (`<slug>.mmd`),
`drawio` (`<slug>.drawio`: the picture's
layout as draw.io shapes; a class is a swimlane with a cell per row, a table
a swimlane with its columns, each line pinned to its boxes with draw.io's UML
or crow's-foot ends) and `json` (`<slug>.classes.json`, `<slug>.erd.json`). The source can be the Python file, Mermaid
(`classDiagram`, `erDiagram`; `.mmd`, or a `.md` with one block) or the JSON
document. `--no-title` leaves the title and description off.

## The page

`--formats html` writes `<slug>.html`, one offline page to look at the
diagram in the editor's light chrome: the drawing with zoom out, the zoom
level (which fits it again) and zoom in, dragging to pan, the wheel and `+`,
`-`, `0` to zoom, and a Download menu with the SVG, a PNG at twice the size
drawn in the page, the Mermaid source, the draw.io file and the document.
The page does not edit the diagram: change the `.py` or `.mmd` and export
again, or open the draw.io file.

## Mermaid

Classes are written as `class Id["Name"] { ... }` blocks with `<<stereotype>>`
and their rows, relations with Mermaid's arrows (`<|--` extends, `<|..`
implements, `-->` uses, `..>` depends, `*--` owns, `o--` has; the parent
first for the triangles) and `: label`; a quadrant tag rides in an
`%% infragram-quadrant` comment; a quote or `#` in a name is written as
Mermaid's entity. Read back: the same, both directions of each
arrow, `Class : +member` lines, `<<stereotype>> Class` lines, plain `--` and
`..` links, and `direction`, `note`, styles and clicks passed over.

Schemas are written as `entity { type name KEY "comment" }` blocks and
`left ||--o{ right : "label"` lines (`..` for a weak relationship); every
Mermaid cardinality mark reads back on either side. Mermaid's type is one
word, so a type with a space or comma (`double precision`, `numeric(10,2)`)
is written with `_` and its exact form rides in an `%% infragram-type`
comment; a comment's double quotes are written as single ones, and a
relationship with no label as `""`. Keys are read in any case and kept as
`PK`, `FK`, `UK`.

## Not yet

The page shows these diagrams; it does not edit them.
