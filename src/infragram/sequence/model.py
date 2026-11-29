"""What a sequence diagram says: who takes part and what passes between them,
in time order.

A sequence is the system-design plugin's request-flow and low-level sequence
views: one critical flow through every layer, each participant tagged with
its quadrant of the 2x2, calls solid, asynchronous messages with an open
head, replies dashed, and the failure path drawn as fragments (``alt``,
``loop``, ``opt``, ``par``, ``critical``) with their guards.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

__all__ = [
    "FRAGMENT_KINDS",
    "KINDS",
    "MESSAGE_KINDS",
    "Branch",
    "Fragment",
    "Message",
    "Note",
    "Participant",
    "SequenceDocument",
]

#: How a participant is drawn: a box, a person (a stadium), a system outside
#: the one drawn (a double border), or a data store (a box with a base line).
KINDS = ("participant", "actor", "external", "database")
#: What a message is: a call that waits (solid, filled head), a message sent
#: and not waited on (solid, open head), or a reply (dashed, open head).
MESSAGE_KINDS = ("call", "async", "reply")
#: The fragments a sequence can group messages in.
FRAGMENT_KINDS = ("alt", "opt", "loop", "par", "critical", "break")

_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class Participant(BaseModel):
    """One lifeline."""

    model_config = {"extra": "forbid"}

    id: str
    name: str
    kind: Literal["participant", "actor", "external", "database"] = "participant"
    #: Its quadrant of the system-design 2x2, drawn under its name.
    quadrant: str = ""
    #: A second line under the name: the technology, the module.
    detail: str = ""
    #: The catalog artwork drawn above the name, as ``collection:icon``
    #: (``aws:rds``, ``infragram:message-queue``); empty draws none.
    icon: str = ""

    @field_validator("icon")
    @classmethod
    def _qualified(cls, value: str) -> str:
        if value and (value.count(":") != 1 or not all(value.split(":"))):
            raise ValueError(f"an icon is collection:icon, like aws:rds ({value!r})")
        return value

    @field_validator("id")
    @classmethod
    def _valid_id(cls, value: str) -> str:
        if not _ID.match(value):
            raise ValueError(f"a participant id is letters, digits and _ ({value!r})")
        return value


class Message(BaseModel):
    """An arrow from one lifeline to another (or to itself)."""

    model_config = {"extra": "forbid"}

    type: Literal["message"] = "message"
    source: str
    target: str
    text: str = ""
    kind: Literal["call", "async", "reply"] = "call"
    #: Its number in the flow, drawn in a circle before its text.
    step: int | None = Field(default=None, ge=1, le=99)


class Note(BaseModel):
    """A note over one lifeline, or spanning two."""

    model_config = {"extra": "forbid"}

    type: Literal["note"] = "note"
    over: list[str]
    text: str

    @field_validator("over")
    @classmethod
    def _one_or_two(cls, value: list[str]) -> list[str]:
        if not 1 <= len(value) <= 2:
            raise ValueError("a note is over one participant or spans two")
        return value


class Branch(BaseModel):
    """One part of a fragment: its guard, and what happens under it."""

    model_config = {"extra": "forbid"}

    guard: str = ""
    events: list[Message | Note | Fragment] = Field(default_factory=list)


class Fragment(BaseModel):
    """Messages grouped under a guard: ``alt`` with its ``else`` branches,
    ``loop``, ``opt``, ``par`` with its ``and`` branches, ``critical``, ``break``."""

    model_config = {"extra": "forbid"}

    type: Literal["fragment"] = "fragment"
    kind: Literal["alt", "opt", "loop", "par", "critical", "break"]
    branches: list[Branch] = Field(default_factory=list)

    @model_validator(mode="after")
    def _branches_it_can_have(self) -> Fragment:
        # Mermaid gives a second branch only to alt (else), par (and) and critical (option)
        if len(self.branches) > 1 and self.kind not in ("alt", "par", "critical"):
            raise ValueError(
                f"a {self.kind} fragment has one branch; only alt, par and critical have more"
            )
        return self


Branch.model_rebuild()


class SequenceDocument(BaseModel):
    """One sequence diagram, as a ``.sequence.json`` file keeps it."""

    model_config = {"extra": "forbid"}

    schema_version: Literal[1] = 1
    kind: Literal["sequence"] = "sequence"
    slug: str
    title: str
    description: str = ""
    participants: list[Participant] = Field(default_factory=list)
    events: list[Message | Note | Fragment] = Field(default_factory=list)

    @field_validator("slug")
    @classmethod
    def _valid_slug(cls, value: str) -> str:
        if not _SLUG.match(value):
            raise ValueError("slug must contain lowercase letters, numbers, and hyphens")
        return value

    def messages(self) -> list[Message]:
        """Every message, fragments opened, in time order."""
        out: list[Message] = []

        def walk(events: list[Message | Note | Fragment]) -> None:
            for event in events:
                if isinstance(event, Message):
                    out.append(event)
                elif isinstance(event, Fragment):
                    for branch in event.branches:
                        walk(branch.events)

        walk(self.events)
        return out

    def check(self) -> list[str]:
        """What is wrong: a message or note naming no participant, an empty fragment."""
        known = {p.id for p in self.participants}
        problems: list[str] = []
        if len(known) != len(self.participants):
            problems.append("two participants share an id")

        def walk(events: list[Message | Note | Fragment], where: str) -> None:
            for event in events:
                if isinstance(event, Message):
                    for end in (event.source, event.target):
                        if end not in known:
                            problems.append(
                                f"{where}message {event.text!r} names no participant {end!r}"
                            )
                elif isinstance(event, Note):
                    problems.extend(
                        f"{where}note {event.text!r} names no participant {end!r}"
                        for end in event.over
                        if end not in known
                    )
                else:
                    if not event.branches:
                        problems.append(f"{where}{event.kind} has nothing in it")
                    for branch in event.branches:
                        walk(branch.events, f"{where}{event.kind} [{branch.guard}]: ")

        walk(self.events, "")
        return problems
