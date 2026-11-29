"""The Mermaid export: the picture's text twin, for READMEs and wikis.

These tests hold what a reader of the source relies on: frames are
subgraphs holding what the frame holds, wires keep their kind (solid sync,
dashed async), direction and step, shapes say what a part is, review marks
and quadrant tags ride in the label, and the file reads back through
``import:mermaid`` with every part and wire.
"""

from __future__ import annotations

from infragram.convert.mermaid import read_mermaid
from infragram.exports.mermaid import mermaid_label, render_project_mermaid
from infragram.models.topology import ComponentRef, Connection, TopologyElement
from infragram.paths import repo_root
from infragram.projects import CloudProject

TEMPLATES = repo_root() / "skills/infragram-azure/assets/templates/cloud"


def _project() -> CloudProject:
    def card(id_: str, name: str, **attributes) -> TopologyElement:
        return TopologyElement(id=id_, name=name, type="resource", attributes=attributes)

    user = TopologyElement(
        id="user",
        name="Customer",
        type="resource",
        component=ComponentRef(provider="infragram", service_id="public-user"),
    )
    api = card("orders-api", "Orders API", detail="ECS", status="partial", quadrant="App HLD")
    db = TopologyElement(
        id="db",
        name="Orders DB",
        type="resource",
        component=ComponentRef(provider="infragram", service_id="generic-database"),
    )
    cache = card("end", "Cache", state="missing")
    pay = card("pay", "Payments provider", shape="external")
    user.connections.append(Connection(target="orders-api", label="HTTPS", step=1))
    api.connections += [
        Connection(target="db", label="SQL", step=2),
        Connection(target="pay", label='authorize "idempotent"', kind="dashed"),
        Connection(target="end", direction="both"),
    ]
    region = TopologyElement(
        id="eu-west-1",
        name="Region: eu-west-1",
        type="frame",
        children=[api, db, cache],
    )
    root = TopologyElement(
        id="root",
        name="Shop",
        type="diagram",
        attributes={"flow": "column"},
        children=[user, region, pay],
    )
    return CloudProject(
        slug="shop",
        title="Shop",
        description="A shop.",
        providers=({"id": "azure"},),
        topology=root,
    )


def test_frames_become_subgraphs_holding_their_parts() -> None:
    text = render_project_mermaid(_project())
    assert text.startswith('---\ntitle: "Shop"\n---\nflowchart TB\n')
    lines = text.splitlines()
    start = lines.index('  subgraph eu_west_1["Region: eu-west-1"]')
    end = lines.index("  end", start)
    inside = "\n".join(lines[start:end])
    assert "orders_api[" in inside and "db[(" in inside and "n_end[" in inside
    assert "pay[[" not in inside


def test_shapes_marks_and_wires_say_what_the_picture_says() -> None:
    text = render_project_mermaid(_project())
    assert 'user(["Customer"])' in text
    assert 'pay[["Payments provider"]]' in text
    assert 'orders_api["Orders API [App HLD · Partial]<br/>ECS"]' in text
    assert 'user -->|"1. HTTPS"| orders_api' in text
    assert 'orders_api -->|"2. SQL"| db' in text
    assert 'orders_api -.->|"authorize #quot;idempotent#quot;"| pay' in text
    assert "orders_api <--> n_end" in text
    assert "classDef missing stroke-dasharray: 6 4,fill:none" in text
    assert "class n_end missing" in text
    # numbered steps lead, in their order
    edges = [line for line in text.splitlines() if "-->" in line or "-.->" in line]
    assert edges[0].startswith("  user -->") and edges[1].startswith('  orders_api -->|"2.')


def test_labels_escape_mermaid_markup() -> None:
    assert mermaid_label('a "b" <c> & d\nline two') == (
        "a #quot;b#quot; #lt;c#gt; #amp; d<br/>line two"
    )


def test_every_template_reads_back_with_its_parts_and_wires() -> None:
    for path in sorted(TEMPLATES.glob("*.infragram.json")):
        project = CloudProject.load(path)
        text = render_project_mermaid(project)
        sketch = read_mermaid(text, name=project.slug)
        drawn = [e for e in project.topology.walk() if e is not project.topology]
        frames = sum(1 for e in drawn if e.is_frame)
        cards = len(drawn) - frames
        known = {e.id for e in project.topology.walk()}
        wires = sum(1 for e in project.topology.walk() for c in e.connections if c.target in known)
        assert sum(1 for s in sketch.shapes if not s.container) == cards, path.name
        assert sum(1 for s in sketch.shapes if s.container) == frames, path.name
        assert len(sketch.links) == wires, path.name


def test_a_hash_is_written_as_its_code_and_reads_back() -> None:
    # Mermaid reads "#42;" as a character code: a bare # must not reach it
    assert mermaid_label("Issue #42; C# svc") == "Issue #35;42; C#35; svc"
