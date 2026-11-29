"""Sequence diagrams: the system-design plugin's request-flow and low-level
sequence views.

Participants with their quadrant tags, calls (solid, filled head),
asynchronous messages (open head), replies (dashed), self-calls, notes, and
the fragments a failure path needs (alt/else, loop, opt, par/and, critical,
break); a numbered flow; drawn as a standalone SVG with its faces; written
to Mermaid ``sequenceDiagram`` and read back as the same sequence; exported
by ``infragram sequence``.
"""

from __future__ import annotations

import json
import re
import runpy
from pathlib import Path

import pytest

from infragram.cli.user.sequence import main as sequence_main
from infragram.sequence import (
    Call,
    Fragment,
    Message,
    Note,
    Reply,
    Send,
    Sequence,
    SequenceDocument,
    read_sequence_mermaid,
    render_sequence_svg,
    write_sequence_mermaid,
)

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())
EXAMPLE = ROOT / "examples" / "system_design_request_flow.py"


def _order() -> SequenceDocument:
    with Sequence("Order", "Placing one.", slug="order") as s:
        client = s.participant("Client", quadrant="app lld", kind="actor")
        api = s.participant("Orders API", quadrant="App HLD", detail="handler")
        db = s.participant("Postgres", kind="database")
        pay = s.participant("Payments", kind="external")
        client >> Call("POST /orders", step=1) >> api
        api >> Call("INSERT", step=2) >> db
        db >> Reply("ok") >> api
        with s.loop("up to 3 tries"):
            api >> Call("authorize") >> pay
            with s.alt("answered"):
                pay >> Reply("authorized") >> api
            with s.otherwise("timed out"):
                api >> Call("wait with jitter") >> api
        with s.par("fan out"):
            api >> Send("OrderPlaced") >> db
        with s.also("and"):
            s.note(api, "audit log")
        api >> Reply("201") >> client
        s.note(client, "3 s budget", to=api)
    return s.document


def test_the_document_keeps_who_said_what_in_order() -> None:
    doc = _order()
    assert [p.quadrant for p in doc.participants] == ["App LLD", "App HLD", "", ""]
    assert [p.kind for p in doc.participants] == ["actor", "participant", "database", "external"]
    kinds = [(m.kind, m.text) for m in doc.messages()]
    assert kinds[0] == ("call", "POST /orders") and kinds[-1] == ("reply", "201")
    assert ("async", "OrderPlaced") in kinds and ("call", "wait with jitter") in kinds
    loop = next(e for e in doc.events if isinstance(e, Fragment) and e.kind == "loop")
    alt = loop.branches[0].events[1]
    assert isinstance(alt, Fragment) and [b.guard for b in alt.branches] == [
        "answered",
        "timed out",
    ]
    assert doc.check() == []
    # the document round-trips through its JSON
    assert SequenceDocument.model_validate_json(doc.model_dump_json()) == doc


def test_otherwise_follows_its_alt_at_once() -> None:
    with Sequence("Bad") as s:
        a, b = s.participant("A"), s.participant("B")
        with s.loop("x"):
            a >> Call("go") >> b
        with pytest.raises(ValueError, match="otherwise follows its alt"):
            with s.otherwise("no"):
                pass


def test_a_message_to_no_one_is_refused() -> None:
    doc = SequenceDocument(
        slug="bad", title="Bad", events=[Message(source="a", target="b", text="hi")]
    )
    with pytest.raises(ValueError, match="names no participant"):
        render_sequence_svg(doc)


def test_the_picture_draws_every_part() -> None:
    svg = render_sequence_svg(_order())
    assert svg.startswith("<svg") and "@font-face" in svg
    assert svg.count("data-participant=") == 4 and svg.count("data-lifeline=") == 4
    assert {"call", "async", "reply"} <= set(re.findall(r'data-message="(\w+)"', svg))
    assert re.findall(r'data-fragment="(\w+)"', svg) == ["loop", "alt", "par"]
    assert svg.count("data-note=") == 2
    assert "[timed out]" in svg and "App HLD" in svg
    # a numbered call carries its step in a circle; replies are dashed
    assert re.search(r"<circle [^>]*/><text [^>]*>1</text>", svg)
    replies = re.findall(r'<g data-message="reply">(.*?)</g>', svg, re.S)
    assert replies and all('stroke-dasharray="6 4"' in r for r in replies)
    # labels carry a halo so lifelines never run through them
    assert 'paint-order="stroke"' in svg
    # the legend says what each line means
    assert "call, waits for the answer" in svg and "reply" in svg


def test_columns_make_room_for_the_longest_label_between_them() -> None:
    with Sequence("Wide") as s:
        a, b = s.participant("A"), s.participant("B")
        a >> Call("x" * 80) >> b
    svg = render_sequence_svg(s.document)
    xs = [float(x) for x in re.findall(r'data-lifeline="[AB]" x1="([\d.]+)"', svg)]
    assert xs[1] - xs[0] >= 80 * 12 * 0.58


def test_mermaid_round_trip_keeps_the_sequence() -> None:
    doc = _order()
    text = write_sequence_mermaid(doc)
    assert text.startswith('---\ntitle: "Order"\n---\nsequenceDiagram\n')
    assert "actor Client as Client [App LLD]" in text
    assert "Client->>Orders_API: 1. POST /orders" in text
    assert "Orders_API-)Postgres: OrderPlaced" in text and "Postgres-->>Orders_API: ok" in text
    assert "  loop up to 3 tries" in text and "    else timed out" in text and "  and and" in text
    back = read_sequence_mermaid(text, slug="order")
    assert back.title == "Order"
    assert [(p.id, p.name, p.kind, p.quadrant, p.detail) for p in back.participants] == [
        (p.id, p.name, p.kind, p.quadrant, p.detail) for p in doc.participants
    ]
    assert [(m.kind, m.text, m.step) for m in back.messages()] == [
        (m.kind, m.text, m.step) for m in doc.messages()
    ]


def test_mermaid_written_elsewhere_reads() -> None:
    text = """sequenceDiagram
    autonumber
    participant U as User
    U->>+API: GET /items
    activate API
    API--)Q: enqueue
    Note right of API: cached for 60 s
    critical in one transaction
      API->>DB: SELECT
    option rolled back
      API->>API: retry
    end
    API-->>-U: 200; done #1
    """
    doc = read_sequence_mermaid(text)
    assert [p.name for p in doc.participants] == ["User", "API", "Q", "DB"]
    assert [m.step for m in doc.messages()] == [1, 2, 3, 4, 5]
    assert doc.messages()[-1].text == "200; done #1"
    assert isinstance(doc.events[2], Note)
    assert render_sequence_svg(doc).count("data-message=") == 5
    with pytest.raises(ValueError, match="never closed"):
        read_sequence_mermaid("sequenceDiagram\n  loop x\n  A->>B: hi\n")
    with pytest.raises(ValueError, match="not a Mermaid sequenceDiagram"):
        read_sequence_mermaid("flowchart LR\n  a-->b\n")


def test_the_command_exports_a_file_of_each_kind(tmp_path: Path, capsys) -> None:
    out = tmp_path / "out"
    assert (
        sequence_main([str(EXAMPLE), "--formats", "svg,mermaid,json", "--output-dir", str(out)])
        == 0
    )
    slug = "system-design-request-flow"
    assert (out / f"{slug}.svg").read_text(encoding="utf-8").startswith("<svg")
    mmd = out / f"{slug}.mmd"
    assert mmd.read_text(encoding="utf-8").count("->>") >= 6
    data = json.loads((out / f"{slug}.sequence.json").read_text(encoding="utf-8"))
    assert data["kind"] == "sequence" and len(data["participants"]) == 8
    # and reads its own Mermaid and JSON back
    again = tmp_path / "again"
    assert sequence_main([str(mmd), "--formats", "json", "--output-dir", str(again)]) == 0
    assert (
        sequence_main(
            [str(out / f"{slug}.sequence.json"), "--formats", "svg", "--output-dir", str(again)]
        )
        == 0
    )
    assert sequence_main([str(EXAMPLE), "--formats", "gif"]) == 2
    assert "SEQUENCE" in capsys.readouterr().out


def test_the_request_flow_example_draws_the_plugins_view() -> None:
    namespace = runpy.run_path(str(EXAMPLE))
    doc = namespace["s"].document
    assert [p.quadrant for p in doc.participants][:4] == [
        "App LLD",
        "Infra HLD",
        "Infra LLD",
        "App LLD",
    ]
    steps = [m.step for m in doc.messages() if m.step]
    assert steps == [1, 2, 3, 4, 5, 6]
    kinds = {e.kind for e in doc.events if isinstance(e, Fragment)}
    assert kinds == {"loop", "opt"}


def test_a_participant_can_carry_catalog_artwork() -> None:
    from infragram.nodes.infragram import databases

    with Sequence("Icons", slug="icons") as s:
        api = s.participant("API", icon="infragram:app-service")
        db = s.participant("Postgres", icon=databases.BrandPostgres)
        rds = s.participant("RDS", icon="azure:sql-database")
        api >> Call("query") >> db
        db >> Call("replicate") >> rds
    doc = s.document
    assert [p.icon for p in doc.participants] == [
        "infragram:app-service",
        "infragram:brand-postgres",
        "azure:sql-database",
    ]
    svg = render_sequence_svg(doc)
    assert svg.count("data-icon=") == 3
    assert svg.count('href="data:image/svg+xml;base64,') == 3
    # Mermaid has no icons: a comment carries them, and reading it back keeps them
    text = write_sequence_mermaid(doc)
    assert "%% infragram-icon RDS azure:sql-database" in text
    assert [p.icon for p in read_sequence_mermaid(text).participants] == [
        p.icon for p in doc.participants
    ]


def test_an_icon_the_catalog_has_not_is_refused() -> None:
    with Sequence("Bad icon") as s:
        s.participant("X", icon="azure:not-a-service")
    with pytest.raises(ValueError, match="no catalog artwork for azure:not-a-service"):
        render_sequence_svg(s.document)
    with pytest.raises(ValueError, match="collection:icon"):
        with Sequence("Bad") as t:
            t.participant("Y", icon="rds")


def test_mermaid_blocks_that_only_shade_or_group_are_read_through() -> None:
    doc = read_sequence_mermaid(
        "sequenceDiagram\n"
        "box Aqua Group\nparticipant A\nparticipant B\nend\n"
        "alt ok\nrect rgb(200, 220, 255)\nA->>B: hi\nend\nelse down\nA->>B: retry\nend\n"
        "accTitle: Orders\naccDescr {\nThe order flow\n}\n"
    )
    (alt,) = doc.events
    assert isinstance(alt, Fragment) and alt.kind == "alt"
    assert [b.guard for b in alt.branches] == ["ok", "down"]
    assert [m.text for b in alt.branches for m in b.events] == ["hi", "retry"]


def test_critical_writes_its_options_and_one_branch_fragments_stay_one() -> None:
    doc = read_sequence_mermaid(
        "sequenceDiagram\ncritical connect\nA->>B: open\noption timeout\nA->>B: log\nend\n"
    )
    text = write_sequence_mermaid(doc)
    assert "  option timeout" in text and "else" not in text
    assert read_sequence_mermaid(text).events == doc.events
    with pytest.raises(ValueError, match="outside an alt, par or critical"):
        read_sequence_mermaid("sequenceDiagram\nloop ever\nA->>B: x\nelse no\nend\n")
    with pytest.raises(ValueError, match="one branch"):
        Fragment(kind="loop", branches=[{"guard": "a"}, {"guard": "b"}])


def test_otherwise_follows_an_alt_whose_case_holds_a_fragment() -> None:
    with Sequence("Cases") as s:
        a, b = s.participant("A"), s.participant("B")
        with s.alt("200"):
            a >> Call("ok") >> b
        with s.otherwise("5xx"):
            with s.opt("retry"):
                a >> Call("again") >> b
        with s.otherwise("4xx"):
            a >> Call("give up") >> b
    (alt,) = s.document.events
    assert [branch.guard for branch in alt.branches] == ["200", "5xx", "4xx"]


def test_mermaid_ids_with_hyphens_kinds_and_empty_numbered_messages() -> None:
    doc = read_sequence_mermaid("sequenceDiagram\napi-gw->>db: 3.\na-b->>a_b: x\n")
    assert [p.id for p in doc.participants] == ["api_gw", "db", "a_b", "a_b_2"]
    first = doc.events[0]
    assert isinstance(first, Message) and first.step == 3 and first.text == ""
    with Sequence("Kinds") as s:
        (
            s.participant("Store", kind="database")
            >> Call("x")
            >> s.participant("Bank", kind="external")
        )
    back = read_sequence_mermaid(write_sequence_mermaid(s.document))
    assert [p.kind for p in back.participants] == ["database", "external"]
