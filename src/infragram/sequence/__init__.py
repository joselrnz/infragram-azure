"""Sequence diagrams: one flow through the system, in time order.

The system-design plugin's request-flow and low-level sequence views: who
takes part (each tagged with its quadrant of the 2x2), what passes between
them (calls, asynchronous messages, replies, numbered as a flow) and how it
fails (``alt``, ``loop``, ``opt``, ``par``, ``critical``, ``break``).
Written with :class:`Sequence`, kept as a ``.sequence.json`` document, drawn
as SVG and PNG, written to draw.io, and written to or read from Mermaid
``sequenceDiagram``.
``infragram sequence`` exports one.
"""

from __future__ import annotations

from .author import Call, Reply, Send, Sequence, latest_sequence
from .drawio import write_sequence_drawio
from .mermaid import read_sequence_mermaid, write_sequence_mermaid
from .model import Branch, Fragment, Message, Note, Participant, SequenceDocument
from .render import render_sequence_svg

__all__ = [
    "Branch",
    "Call",
    "Fragment",
    "Message",
    "Note",
    "Participant",
    "Reply",
    "Send",
    "Sequence",
    "SequenceDocument",
    "latest_sequence",
    "read_sequence_mermaid",
    "render_sequence_svg",
    "write_sequence_drawio",
    "write_sequence_mermaid",
]
