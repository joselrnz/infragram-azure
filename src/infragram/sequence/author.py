"""Writing a sequence diagram as it would be described.

::

    from infragram.sequence import Sequence, Call, Reply, Send

    with Sequence("Place an order", "One request through every layer.") as s:
        client = s.participant("Client", quadrant="App LLD", kind="actor")
        api = s.participant("Orders API", quadrant="App HLD")
        db = s.participant("Postgres", quadrant="Infra HLD", kind="database")

        client >> Call("POST /orders", step=1) >> api
        api >> Call("INSERT order + outbox", step=2) >> db
        db >> Reply("ok") >> api
        with s.alt("payment provider slow"):
            api >> Call("authorize (3 s timeout)") >> api
        with s.otherwise("in time"):
            ...
        api >> Reply("201 Created") >> client
        s.note(api, "timeout budget 3 s")

Messages are recorded in the order they are written; ``with s.loop(...)``,
``s.opt``, ``s.alt`` (then ``s.otherwise`` for each ``else``), ``s.par``
(then ``s.also``), ``s.critical`` and ``s.break_`` group what is written
inside them.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Iterator
from typing import Literal

from .model import Branch, Fragment, Message, Note, Participant, SequenceDocument

__all__ = ["Call", "Reply", "Send", "Sequence", "latest_sequence"]

_LATEST: list[Sequence] = []


def latest_sequence() -> Sequence | None:
    """The last sequence a file closed (what ``infragram sequence`` exports)."""
    return _LATEST[-1] if _LATEST else None


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-") or "sequence"


def _icon_id(icon: object) -> str:
    """A node class, an instance of one, or ``collection:icon`` as an id."""
    if icon is None or icon == "":
        return ""
    if isinstance(icon, str):
        return icon.strip()
    collection, slug = getattr(icon, "COLLECTION", ""), getattr(icon, "ICON", "")
    if not (collection and slug):
        raise ValueError(f"icon is a node class or 'collection:icon', not {icon!r}")
    return f"{collection}:{slug}"


class _Arrow:
    kind = "call"

    def __init__(self, text: str = "", *, step: int | None = None) -> None:
        self.text = text
        self.step = step
        self.source: _Lifeline | None = None

    def __rshift__(self, target: _Lifeline) -> _Lifeline:
        if self.source is None:
            raise TypeError("write it as a >> Call('...') >> b")
        self.source.sequence._add(
            Message(
                source=self.source.id,
                target=target.id,
                text=self.text,
                kind=self.kind,
                step=self.step,
            )
        )
        return target


class Call(_Arrow):
    """A call that waits for its answer: a solid line, a filled head."""

    kind = "call"


class Send(_Arrow):
    """A message sent and not waited on: a solid line, an open head."""

    kind = "async"


class Reply(_Arrow):
    """The answer to a call: a dashed line, an open head."""

    kind = "reply"


class _Lifeline:
    """A participant as the file holds it: ``a >> Call("...") >> b``."""

    def __init__(self, sequence: Sequence, participant: Participant) -> None:
        self.sequence = sequence
        self.participant = participant

    @property
    def id(self) -> str:
        return self.participant.id

    def __rshift__(self, arrow: _Arrow) -> _Arrow:
        arrow.source = self
        return arrow


class Sequence:
    """A sequence diagram being written; see the module."""

    def __init__(self, title: str, description: str = "", *, slug: str | None = None) -> None:
        self.document = SequenceDocument(
            slug=slug or _slugify(title), title=title, description=description
        )
        # where the next event goes: the document, or the branch being written
        self._stack: list[list] = [self.document.events]

    def __enter__(self) -> Sequence:
        return self

    def __exit__(self, *exc: object) -> Literal[False]:
        _LATEST.append(self)
        return False

    def participant(
        self,
        name: str,
        *,
        quadrant: str = "",
        kind: str = "participant",
        detail: str = "",
        icon: object = None,
        id: str | None = None,
    ) -> _Lifeline:
        """A lifeline, in the order they stand left to right. ``icon`` draws
        catalog artwork above its name: a node class (``databases.RDS``), one
        of its instances, or an id (``"aws:rds"``, ``"infragram:message-queue"``)."""
        from ..nodes._base import _quadrant

        base = id or re.sub(r"\W+", "_", name).strip("_") or "p"
        if base[0].isdigit():
            base = f"p_{base}"
        taken = {p.id for p in self.document.participants}
        pid, n = base, 2
        while pid in taken:
            pid, n = f"{base}_{n}", n + 1
        participant = Participant(
            id=pid,
            name=name,
            kind=kind,
            quadrant=_quadrant(name, quadrant) if quadrant else "",
            detail=detail,
            icon=_icon_id(icon),
        )
        self.document.participants.append(participant)
        return _Lifeline(self, participant)

    def _add(self, event: Message | Note | Fragment) -> None:
        self._stack[-1].append(event)

    def note(self, over: _Lifeline, text: str, *, to: _Lifeline | None = None) -> None:
        """A note over one lifeline, or from ``over`` to ``to``."""
        self._add(Note(over=[over.id] + ([to.id] if to else []), text=text))

    @contextlib.contextmanager
    def _fragment(self, kind: str, guard: str) -> Iterator[None]:
        fragment = Fragment(kind=kind, branches=[Branch(guard=guard)])
        self._add(fragment)
        self._stack.append(fragment.branches[0].events)
        try:
            yield
        finally:
            self._stack.pop()

    @contextlib.contextmanager
    def _more(self, kind: str, guard: str) -> Iterator[None]:
        # the fragment just closed at this level, however deep its own branches went
        current = self._stack[-1]
        fragment = current[-1] if current else None
        if not isinstance(fragment, Fragment) or fragment.kind != kind:
            raise ValueError(
                f"{'otherwise' if kind == 'alt' else 'also'} follows its {kind} at once"
            )
        branch = Branch(guard=guard)
        fragment.branches.append(branch)
        self._stack.append(branch.events)
        try:
            yield
        finally:
            self._stack.pop()

    def alt(self, guard: str):
        """What happens when ``guard`` holds; ``otherwise`` adds each other case."""
        return self._fragment("alt", guard)

    def otherwise(self, guard: str = "else"):
        """The next case of the ``alt`` just written."""
        return self._more("alt", guard)

    def opt(self, guard: str):
        """What happens only when ``guard`` holds."""
        return self._fragment("opt", guard)

    def loop(self, guard: str):
        """What repeats while ``guard`` holds: ``up to 3 tries, backoff with jitter``."""
        return self._fragment("loop", guard)

    def par(self, guard: str = ""):
        """What runs at the same time; ``also`` adds each other strand."""
        return self._fragment("par", guard)

    def also(self, guard: str = ""):
        """The next strand of the ``par`` just written."""
        return self._more("par", guard)

    def critical(self, guard: str):
        """What must happen as one: a transaction, a lock held."""
        return self._fragment("critical", guard)

    def break_(self, guard: str):
        """What ends the sequence when ``guard`` holds: give up, degrade."""
        return self._fragment("break", guard)
