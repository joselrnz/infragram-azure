"""Class diagrams and entity-relationship diagrams: the system-design
plugin's low-level views of one module.

:class:`ClassDiagram` draws classes, interfaces and how they depend on,
use, extend, implement, own or hold one another; :class:`ERDiagram` draws a
schema's tables, columns and keys, with crow's-foot ends for how many. Both
are kept as JSON documents, drawn as SVG and PNG in the house look, written
to draw.io, and written to or read from Mermaid (``classDiagram``, ``erDiagram``).
``infragram classes`` and ``infragram erd`` export one.
"""

from __future__ import annotations

from .classes import (
    ClassBox,
    ClassDiagram,
    ClassDocument,
    Relation,
    latest_class_diagram,
    read_class_mermaid,
    render_class_svg,
    write_class_mermaid,
)
from .drawio import write_class_drawio, write_er_drawio
from .erd import (
    Column,
    Entity,
    ERDiagram,
    ERDocument,
    Relationship,
    latest_er_diagram,
    read_er_mermaid,
    render_er_svg,
    write_er_mermaid,
)

__all__ = [
    "ClassBox",
    "ClassDiagram",
    "ClassDocument",
    "Column",
    "ERDiagram",
    "ERDocument",
    "Entity",
    "Relation",
    "Relationship",
    "latest_class_diagram",
    "latest_er_diagram",
    "read_class_mermaid",
    "read_er_mermaid",
    "render_class_svg",
    "render_er_svg",
    "write_class_drawio",
    "write_class_mermaid",
    "write_er_drawio",
    "write_er_mermaid",
]
