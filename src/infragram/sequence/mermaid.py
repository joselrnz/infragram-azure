"""A sequence diagram as Mermaid ``sequenceDiagram`` source, and back.

Written: ``participant``/``actor`` lines (a quadrant tag and detail ride in
the label, ``Orders API [App HLD]``), ``->>`` for a call, ``-)`` for an
asynchronous message, ``-->>`` for a reply, ``Note over a,b:``, and the
fragments as ``alt``/``else``, ``opt``, ``loop``, ``par``/``and``,
``critical``, ``break`` closed by ``end``. A step leads its text (``1. POST
/orders``).

Read: the same, plus what Mermaid writers commonly use besides -- ``->`` and
``-->`` (lines without heads, read as a call and a reply), ``-x``,
``autonumber`` (numbers every message from 1), ``activate`` and
``deactivate`` (passed over), ``Note left of`` and ``right of`` (over the
one participant), and participants named only by their first message.
"""

from __future__ import annotations

import re

from .model import Branch, Fragment, Message, Note, Participant, SequenceDocument

__all__ = ["read_sequence_mermaid", "write_sequence_mermaid"]

_ARROWS = {"call": "->>", "async": "-)", "reply": "-->>"}
_JOINERS = {"alt": "else", "par": "and", "critical": "option"}
_QUADRANT = re.compile(r"\s*\[(Infra HLD|Infra LLD|App HLD|App LLD)\]\s*$")


def _clean(text: str) -> str:
    """Text as Mermaid reads it: lines as <br/>, # and ; as entities."""
    text = re.sub(r"[#;]", lambda m: "#35;" if m.group() == "#" else "#59;", text)
    return text.replace("\n", "<br/>")


def write_sequence_mermaid(doc: SequenceDocument) -> str:
    """The sequence as Mermaid source."""
    title = doc.title.replace('"', "'")
    lines = ["---", f'title: "{title}"', "---", "sequenceDiagram"]
    for p in doc.participants:
        word = "actor" if p.kind == "actor" else "participant"
        label = p.name + (f"<br/>{p.detail}" if p.detail else "")
        label += f" [{p.quadrant}]" if p.quadrant else ""
        lines.append(f"  {word} {p.id} as {_clean(label)}")
        if p.icon:
            # Mermaid draws no icons; infragram reads this comment back
            lines.append(f"  %% infragram-icon {p.id} {p.icon}")
        if p.kind in ("external", "database"):
            lines.append(f"  %% infragram-kind {p.id} {p.kind}")

    def walk(events: list, pad: str) -> None:
        for event in events:
            if isinstance(event, Message):
                text = f"{event.step}. {event.text}" if event.step else event.text
                lines.append(
                    f"{pad}{event.source}{_ARROWS[event.kind]}{event.target}: {_clean(text)}"
                )
            elif isinstance(event, Note):
                lines.append(f"{pad}Note over {','.join(event.over)}: {_clean(event.text)}")
            else:
                # the model gives only these three a second branch
                joiner = _JOINERS.get(event.kind, "else")
                for index, branch in enumerate(event.branches):
                    head = event.kind if index == 0 else joiner
                    lines.append(f"{pad}{head} {_clean(branch.guard)}".rstrip())
                    walk(branch.events, pad + "  ")
                lines.append(f"{pad}end")

    walk(doc.events, "  ")
    return "\n".join(lines) + "\n"


_PARTICIPANT = re.compile(r"^(participant|actor)\s+(\S+?)(?:\s+as\s+(.+))?$")
# an id may hold a hyphen (api-gw->>db); the lazy id stops at the first arrow
_MESSAGE = re.compile(
    r"^([^\s:+]+?)\s*(-->>|->>|--\)|-\)|-->|->|--x|-x)\s*[+-]?\s*([^\s:]+)\s*:\s*(.*)$"
)
_NOTE = re.compile(r"^note\s+(over|left of|right of)\s+([^:]+):\s*(.*)$", re.IGNORECASE)
_KINDS = {"-->>": "reply", "-->": "reply", "--)": "async", "-)": "async", "--x": "reply"}
_OPEN = ("alt", "opt", "loop", "par", "critical", "break")
# blocks that only shade or group lifelines: read through, their end closes them
_PLAIN = ("rect", "box")
_STEP = re.compile(r"^(\d{1,2})\.(?:\s+(.*))?$")


def _unclean(text: str) -> str:
    text = text.replace("<br/>", "\n").replace("<br>", "\n")
    return re.sub(r"#(35|59);", lambda m: "#" if m.group(1) == "35" else ";", text)


def read_sequence_mermaid(text: str, *, slug: str = "sequence") -> SequenceDocument:
    """A Mermaid ``sequenceDiagram`` as a sequence; a ValueError names a line it cannot read."""
    title = ""
    body = text.replace("\r\n", "\n").split("\n")
    if body and body[0].strip() == "---":
        end = next((i for i in range(1, len(body)) if body[i].strip() == "---"), 0)
        for line in body[1:end]:
            if line.strip().startswith("title:"):
                title = line.split(":", 1)[1].strip().strip('"').strip("'")
        body = body[end + 1 :]
    joined = "\n".join(body)
    icons = dict(re.findall(r"^\s*%%\s*infragram-icon\s+(\S+)\s+(\S+:\S+)\s*$", joined, re.M))
    kinds = dict(
        re.findall(r"^\s*%%\s*infragram-kind\s+(\S+)\s+(external|database)\s*$", joined, re.M)
    )
    # accDescr { ... } spans lines: drop the block before reading line by line
    joined = re.sub(r"(?ims)^\s*accDescr\s*\{.*?\}\s*$", "", joined)
    lines = [
        line.strip()
        for line in joined.split("\n")
        if line.strip() and not line.strip().startswith("%%")
    ]
    if not lines or lines[0] != "sequenceDiagram":
        raise ValueError("not a Mermaid sequenceDiagram (it should start with `sequenceDiagram`)")
    doc = SequenceDocument(slug=slug, title=title or "Sequence")
    known: dict[str, Participant] = {}
    stack: list[list] = [doc.events]
    # what each open block is: a fragment, or None for a rect or box
    fragments: list[Fragment | None] = []
    autonumber = 0

    def meet(pid: str, label: str = "", kind: str = "participant") -> None:
        if pid in known:
            return
        label = _unclean(label or pid)
        quadrant = _QUADRANT.search(label)
        name, _, detail = (label[: quadrant.start()] if quadrant else label).partition("\n")
        safe = re.sub(r"\W", "_", pid)
        safe = safe if safe[:1].isalpha() or safe[:1] == "_" else f"p_{safe}"
        taken = {p.id for p in doc.participants}
        unique, n = safe, 2
        while unique in taken:  # a-b and a_b are two participants
            unique, n = f"{safe}_{n}", n + 1
        participant = Participant(
            id=unique,
            name=name.strip(),
            detail=detail.strip(),
            kind=kind,
            quadrant=quadrant.group(1) if quadrant else "",
        )
        known[pid] = participant
        doc.participants.append(participant)

    for number, line in enumerate(lines[1:], start=2):
        lowered = line.casefold()
        if lowered.startswith("title "):
            doc.title = line[6:].strip()
            continue
        if lowered.startswith("autonumber"):
            autonumber = 1
            continue
        if lowered.startswith(("activate ", "deactivate ", "create ", "destroy ")):
            continue
        if lowered.startswith(("acctitle", "accdescr")):
            continue
        found = _PARTICIPANT.match(line)
        if found:
            meet(
                found.group(2),
                found.group(3) or "",
                "actor" if found.group(1) == "actor" else "participant",
            )
            continue
        found = _NOTE.match(line)
        if found:
            over = [part.strip() for part in found.group(2).split(",")][:2]
            for pid in over:
                meet(pid)
            stack[-1].append(
                Note(over=[known[pid].id for pid in over], text=_unclean(found.group(3)))
            )
            continue
        word = lowered.split(" ", 1)[0]
        guard = line[len(word) :].strip()
        if word in _PLAIN:
            fragments.append(None)
            continue
        if word in _OPEN:
            fragment = Fragment(kind=word, branches=[Branch(guard=_unclean(guard))])
            stack[-1].append(fragment)
            fragments.append(fragment)
            stack.append(fragment.branches[0].events)
            continue
        if word in ("else", "and", "option"):
            open_fragment = fragments[-1] if fragments else None
            if open_fragment is None or open_fragment.kind not in _JOINERS:
                raise ValueError(f"line {number}: {word} outside an alt, par or critical")
            branch = Branch(guard=_unclean(guard))
            open_fragment.branches.append(branch)
            stack[-1] = branch.events
            continue
        if word == "end":
            if not fragments:
                raise ValueError(f"line {number}: end with nothing open")
            if fragments.pop() is not None:
                stack.pop()
            continue
        found = _MESSAGE.match(line)
        if found:
            source, arrow, target, said = found.groups()
            meet(source)
            meet(target)
            said = _unclean(said)
            step = None
            numbered = _STEP.match(said)
            if numbered:
                step, said = int(numbered.group(1)), numbered.group(2) or ""
            elif autonumber:
                step, autonumber = autonumber, autonumber + 1
            stack[-1].append(
                Message(
                    source=known[source].id,
                    target=known[target].id,
                    text=said,
                    kind=_KINDS.get(arrow, "call"),
                    step=step if step and step <= 99 else None,
                )
            )
            continue
        raise ValueError(f"line {number}: cannot read {line!r}")
    if fragments:
        last = fragments[-1]
        raise ValueError(f"{last.kind if last else 'a rect or box'} is never closed with end")
    for pid, icon in icons.items():
        if pid in known:
            known[pid].icon = icon
    by_id = {p.id: p for p in doc.participants}
    for pid, kind in kinds.items():
        if pid in by_id:  # the writer names participants by their own id
            by_id[pid].kind = kind
    return doc
