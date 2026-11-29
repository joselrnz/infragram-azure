"""A diagram as Mermaid flowchart source (``.mmd``): the text twin of the
picture, for a README, a wiki or a design doc that renders Mermaid.

The picture stays the reference; this file says the same things in Mermaid's
words so a reader without Infragram can still follow it:

* A frame is a ``subgraph`` named by its caption, holding what it holds, in
  the frame's own order.
* A component is a node labelled with its name and detail line. Its shape
  says what it is: a person is a stadium ``([ ])``, an external system a
  double-bordered box ``[[ ]]``, a database a cylinder ``[( )]``, a hexagon
  ``{{ }}``, a note an asymmetric flag ``>]``, anything else a box.
* A wire is an edge: solid ``-->`` for sync, dashed ``-.->`` for async (a
  dotted wire too, Mermaid has one broken line), ``<-->`` when it runs both
  ways and ``---`` when it has no head. A numbered step leads its label.
* A review mark (``status``), a quadrant tag (``quadrant``) and a missing
  tier (``state: missing``) ride along: the mark and tag in the label, the
  missing tier as a dashed class. Standby and off parts get their own class.

The direction is the diagram's own: a row reads ``LR``, a column ``TB``.
Every node keeps its Infragram id as its Mermaid id (made safe for Mermaid),
so the file reads back through ``import:mermaid`` with the same parts.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from ..catalog.components import component_category
from ..models.topology import Connection, TopologyElement
from ..projects import CloudProject

__all__ = ["render_project_mermaid", "mermaid_label"]

#: Words Mermaid reads as syntax when they stand as an id.
_RESERVED = {
    "end",
    "graph",
    "subgraph",
    "flowchart",
    "style",
    "class",
    "classdef",
    "click",
    "default",
}

#: How each wire kind draws: (no head, forward, both ways).
_LINES = {
    "solid": ("---", "-->", "<-->"),
    "dashed": ("-.-", "-.->", "<-.->"),
    "dotted": ("-.-", "-.->", "<-.->"),
}

#: Review marks as the picture words them (render-metrics.json review).
STATUS_WORDS = {
    "present": "Present",
    "partial": "Partial",
    "risk": "Risk",
    "spof": "SPOF",
    "missing": "Missing",
    "unknown": "Unknown",
    "n/a": "N/A",
}

_PERSON_IDS = (
    "public-user",
    "public-users",
    "administrator",
    "client-user",
    "client-users",
    "user",
    "users",
)


def mermaid_label(text: str) -> str:
    """Text as the inside of a quoted Mermaid label: quotes and the
    characters Mermaid reads as markup written as entities, lines as ``<br/>``."""
    # "#" first: Mermaid reads "#42;" as a character code, so a bare # is written as one
    text = text.replace("#", "#35;").replace("&", "#amp;").replace('"', "#quot;")
    text = text.replace("<", "#lt;").replace(">", "#gt;")
    return "<br/>".join(part.strip() for part in text.splitlines() if part.strip())


class _Ids:
    """Infragram ids -> ids Mermaid accepts, each unique."""

    def __init__(self) -> None:
        self._given: dict[str, str] = {}
        self._used: set[str] = set()

    def __call__(self, element_id: str) -> str:
        if element_id in self._given:
            return self._given[element_id]
        base = re.sub(r"[^A-Za-z0-9_]", "_", element_id).strip("_") or "n"
        if base[0].isdigit() or base.casefold() in _RESERVED:
            base = f"n_{base}"
        name, n = base, 2
        while name in self._used:
            name, n = f"{base}_{n}", n + 1
        self._used.add(name)
        self._given[element_id] = name
        return name


def _shape(element: TopologyElement) -> tuple[str, str]:
    """The brackets a node is drawn in."""
    attributes = element.attributes
    shape = attributes.get("shape", "")
    service = element.component.service_id if element.component else ""
    if shape == "stadium" or service in _PERSON_IDS:
        return "([", "])"
    if shape == "external":
        return "[[", "]]"
    if shape == "hexagon":
        return "{{", "}}"
    if shape == "ellipse":
        return "((", "))"
    if shape == "note":
        return ">", "]"
    # the shared primitives carry no provider category: their ids say it
    stored = component_category(element) == "databases" or any(
        word in service for word in ("database", "postgres", "mysql", "mariadb", "sql")
    )
    if stored and not any(word in service for word in ("cache", "redis", "valkey", "proxy")):
        return "[(", ")]"
    return "[", "]"


def _caption(element: TopologyElement) -> str:
    attributes = element.attributes
    lines = [element.name]
    # the quadrant tag then the status word, as the picture reads them
    marks = []
    quadrant = str(attributes.get("quadrant", "")).strip()
    if quadrant:
        marks.append(quadrant)
    status = str(attributes.get("status", "")).strip()
    if status:
        marks.append(STATUS_WORDS.get(status, status))
    if marks:
        lines[0] = f"{element.name} [{' · '.join(marks)}]"
    detail = str(attributes.get("detail", "") or "").strip()
    if detail:
        lines.extend(detail.splitlines())
    count = attributes.get("replicas")
    if isinstance(count, int) and count > 1:
        lines.append(f"×{count}")
    return mermaid_label("\n".join(lines))


def _class_of(element: TopologyElement) -> str | None:
    state = str(element.attributes.get("state", "")).strip()
    if state == "missing" or element.attributes.get("status") == "missing":
        return "missing"
    if state in {"standby", "off"}:
        return state
    return None


def _edge(source: str, target: str, connection: Connection, ids: _Ids) -> str:
    lines = _LINES.get(connection.kind, _LINES["solid"])
    arrow = {"none": lines[0], "both": lines[2]}.get(connection.direction, lines[1])
    label = connection.label.strip()
    if connection.step is not None:
        label = f"{connection.step}. {label}".strip()
    text = f'|"{mermaid_label(label)}"|' if label else ""
    return f"{ids(source)} {arrow}{text} {ids(target)}"


def _walk(
    element: TopologyElement,
    ids: _Ids,
    out: list[str],
    classes: dict[str, list[str]],
    depth: int,
) -> None:
    pad = "  " * depth
    for child in element.children:
        node = ids(child.id)
        if child.is_frame:
            out.append(f'{pad}subgraph {node}["{mermaid_label(child.name)}"]')
            _walk(child, ids, out, classes, depth + 1)
            out.append(f"{pad}end")
        else:
            left, right = _shape(child)
            out.append(f'{pad}{node}{left}"{_caption(child)}"{right}')
        kind = _class_of(child)
        if kind:
            classes.setdefault(kind, []).append(node)


def _connections(root: TopologyElement) -> Iterable[tuple[str, Connection]]:
    for element in root.walk():
        for connection in element.connections:
            yield element.id, connection


#: Dashed for a tier the flows need but nobody built; faint for standby and off.
_CLASS_DEFS = {
    "missing": "stroke-dasharray: 6 4,fill:none",
    "standby": "opacity:0.55",
    "off": "opacity:0.25",
}


def render_project_mermaid(project: CloudProject) -> str:
    """The project's topology as Mermaid flowchart source."""
    root = project.topology
    flow = root.attributes.get("flow", "row")
    direction = "TB" if flow == "column" else "LR"
    ids = _Ids()
    body: list[str] = []
    classes: dict[str, list[str]] = {}
    _walk(root, ids, body, classes, 1)

    known = {element.id for element in root.walk()}
    edges = [
        "  " + _edge(source, connection.target, connection, ids)
        for source, connection in _connections(root)
        if connection.target in known
    ]
    edges.sort(key=lambda line: _step_key(line))

    # quoted, so a colon in the title is not read as YAML
    title = project.title.replace("\\", "\\\\").replace('"', '\\"')
    lines = ["---", f'title: "{title}"', "---", f"flowchart {direction}"]
    lines += body
    lines += edges
    for kind, members in classes.items():
        lines.append(f"  classDef {kind} {_CLASS_DEFS[kind]}")
        lines.append(f"  class {','.join(members)} {kind}")
    legend = [f"%% {key}: {meaning}" for key, meaning in project.presentation.legend]
    if legend:
        lines += ["%% Legend", *legend]
    return "\n".join(lines) + "\n"


def _step_key(line: str) -> tuple[int, int]:
    match = re.search(r'\|"(\d+)\. ', line)
    return (0, int(match.group(1))) if match else (1, 0)
