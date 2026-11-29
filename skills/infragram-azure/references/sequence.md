# Sequence diagrams

A sequence diagram shows one flow through the system in time order: who takes
part, what passes between them, and how it fails. It is the system-design
plugin's request-flow view (one critical request through every layer) and its
low-level sequence view (one module, failure path included). An architecture
picture shows where things are; a sequence shows what happens when a user
does something.

## Writing one

```python
from infragram.sequence import Call, Reply, Send, Sequence

with Sequence("Place an order", "One POST /orders through every layer.") as s:
    client = s.participant("Client", quadrant="App LLD", kind="actor")
    api = s.participant("Orders API", quadrant="App HLD", detail="handler")
    db = s.participant("Postgres", quadrant="Infra HLD", kind="database")
    pay = s.participant("Payments", quadrant="App HLD", kind="external")

    client >> Call("POST /orders, Idempotency-Key", step=1) >> api
    api >> Call("INSERT order + outbox", step=2) >> db
    db >> Reply("committed") >> api
    with s.loop("up to 3 tries, backoff with jitter"):
        api >> Call("authorize, 3 s timeout") >> pay
        with s.alt("answered"):
            pay >> Reply("authorized") >> api
        with s.otherwise("timed out"):
            api >> Call("wait 200-800 ms") >> api
    api >> Send("OrderPlaced") >> db
    api >> Reply("201 Created") >> client
    s.note(client, "timeout budget 3 s", to=api)
```

- `s.participant(name, quadrant=, kind=, detail=)` adds a lifeline, left to
  right in the order written. `quadrant` is one of Infra HLD, Infra LLD, App
  HLD, App LLD, drawn under the name. `kind` is `participant` (a box),
  `actor` (a person, a stadium), `external` (a system outside the one drawn,
  a double border) or `database`.
- `icon=` draws catalog artwork above the name: a node class
  (`icon=databases.SQLDatabase`, `icon=integration.Port`), one of its instances, or
  an id (`icon="azure:sql-database"`, `icon="infragram:message-queue"`), any component
  `infragram-azure find` lists. Once one participant has an icon the row of heads
  grows to hold it and every name starts at the same height. An id the
  catalog has no artwork for is refused when the sequence is drawn.
- `a >> Call("...") >> b` is a call that waits for its answer: a solid line
  with a filled head. `Send` is a message not waited on: an open head.
  `Reply` is an answer: a dashed line with an open head. A participant
  calling itself draws a loop on the right of its lifeline. `step=n` numbers
  a message in the flow, in a dark circle as an architecture picture's steps
  are.
- `s.note(a, "text")` is a note over one lifeline; `to=b` spans two. A line
  break in the text is a line break in the note.
- Fragments group what is written inside them: `with s.loop(guard)`,
  `s.opt(guard)`, `s.alt(guard)` then `s.otherwise(guard)` for each other
  case, `s.par(guard)` then `s.also(guard)` for each other strand,
  `s.critical(guard)`, `s.break_(guard)`. They nest. Only `alt`, `par` and
  `critical` take more than one branch, as in Mermaid.

## Exporting one

```bash
infragram-azure sequence examples/system_design_request_flow.py --formats svg,png,html,mermaid,drawio,json --output-dir dist
```

`--formats` takes `svg`, `png` (drawn from the SVG at `--scale`, 1 to 4,
default 2), `html` (a page to look at it, below), `mermaid` (`<slug>.mmd`),
`drawio` (`<slug>.drawio`, below) and
`json` (`<slug>.sequence.json`, the document). The source can be the Python file, a Mermaid `sequenceDiagram`
(`.mmd`, or a `.md` with one mermaid block) or a `.sequence.json`, so a
sequence written in Mermaid elsewhere is drawn the same way. `--no-title`
leaves the title and description off the picture.

The picture: participants in a row with their name, detail and quadrant tag;
dashed lifelines; messages down the page with every label on a paper-coloured
halo, so no lifeline or frame runs through the words; fragments as outlined
frames with their operator in a corner tab and each guard in brackets, a
branch after the first under a dashed divider; notes as folded-corner boxes;
and a legend row saying what each line means. Columns stand far enough apart
for the longest label between them.

## Mermaid

Written: `participant` and `actor` lines (the detail and quadrant ride in the
label, `Orders API<br/>handler [App HLD]`), `->>` for a call, `-)` for an
asynchronous message, `-->>` for a reply, `Note over a,b:`, the fragments
(`else`, `and` and `option` for the later branches of an alt, a par and a
critical) closed by `end`, and a step leading its
text (`1. POST /orders`). Read: the same, and what other Mermaid writers use:
`->` and `-->`, `-x`, `autonumber`, `activate`/`deactivate` and `+`/`-`
(passed over), `Note left of`/`right of`, `critical` with `option`, `rect`
and `box` blocks (read through: what they hold is kept, the shading is not),
`accTitle` and `accDescr` (passed over), ids with a hyphen (`api-gw`, read as
`api_gw`), and participants named only by their first message. Mermaid draws no icons: a participant's
icon is written as a comment, `%% infragram-icon Postgres azure:sql-database`, which
Mermaid ignores and `infragram-azure sequence` reads back; an `external` or
`database` participant's kind rides in `%% infragram-kind` the same way. A `#` or `;` in a text is
written as Mermaid's entity and read back as itself.

`import:mermaid` reads architecture kinds only; given a `sequenceDiagram` it
says to use `infragram-azure sequence`.

## The page

`--formats html` writes `<slug>.html`, one offline page to look at the
diagram in the editor's light chrome: the drawing with zoom out, the zoom
level (which fits it again) and zoom in, dragging to pan, the wheel and `+`,
`-`, `0` to zoom, and a Download menu with the SVG, a PNG at twice the size
drawn in the page, the Mermaid source, the draw.io file and the document.
The page does not edit the diagram: change the `.py` or `.mmd` and export
again, or open the draw.io file.

## draw.io

`--formats drawio` writes the picture's own layout as draw.io shapes, to keep
editing in draw.io, Confluence or VS Code: each participant a UML lifeline
(its name, detail, quadrant tag and icon in the head; a person's head a
stadium), each message an arrow pinned to its two lifelines at its height
(a filled head for a call, an open one for an asynchronous message, dashed
for a reply, a self-call a loop), its step leading its text (`1. POST
/orders`), fragments as UML frames with each guard in brackets, notes as
draw.io notes. Text is set in Inter where it is installed, else a sans face.

## Not yet

The page shows a sequence; it does not edit one.
