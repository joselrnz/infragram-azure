"""The system-design plugin's remaining views and marks.

Replica counts (``.replicas(3)`` drawn ``×3``), the deployment view's facts
in a fixed order (``.deployment()``), evidence footnotes the legend resolves
to files (``.evidence()``), a layer band for the layered overview
(``Band``), the 2x2 as a frame (``Quadrants``), a gap drawn as a bare glyph,
and the ``single-point-of-failure`` policy rule.
"""

from __future__ import annotations

import re
import runpy
from pathlib import Path

import pytest

from infragram.author import Diagram, Edge
from infragram.exports import render_project_svg
from infragram.nodes import Band, Box, Group, Quadrants, reset_ids
from infragram.nodes.infragram import compute, databases, networking
from infragram.review.policy import RULES, diagram_findings

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".claude-plugin").is_dir())


def _card(node) -> None:
    node.attributes["editor_display_mode"] = "card"


def test_replicas_and_deployment_are_checked_and_written() -> None:
    reset_ids()
    api = compute.AppService("orders-api", "ECS")
    api.deployment(replicas=3, zones=2, scale_on="requests per target", minimum=3, maximum=10)
    assert api.attributes["detail"] == (
        "ECS\n3 replicas · 2 zones · scales on requests per target, 3 to 10"
    )
    assert api.attributes["deployment"]["replicas"] == 3
    assert "replicas" not in api.attributes, "the line says the copies already"
    assert compute.Worker("w").replicas(2).attributes["replicas"] == 2
    with pytest.raises(ValueError, match="whole number"):
        compute.Worker("w").replicas(0)
    with pytest.raises(ValueError, match="above maximum"):
        compute.Worker("w").deployment(minimum=5, maximum=2)
    with pytest.raises(ValueError, match="at least one fact"):
        compute.Worker("w").deployment()


def test_a_card_draws_its_count_and_footnote_and_the_legend_resolves_it() -> None:
    reset_ids()
    with Diagram("Marks", "d", slug="marks") as diagram:
        api = compute.AppService("orders-api").replicas(3).quadrant("App HLD")
        api.evidence("infra/ecs.tf:40", "infra/ecs.tf:40", "services/orders/Dockerfile:1")
        _card(api)
        db = databases.GenericDatabase("Orders DB").evidence("infra/rds.tf:12")
        _card(db)
        api >> Edge("SQL") >> db
    assert api.attributes["evidence"] == ["infra/ecs.tf:40", "services/orders/Dockerfile:1"]
    svg = render_project_svg(diagram.to_project())
    assert re.search(r'data-review-replicas="3"[^>]*>×3<', svg)
    assert re.search(r'data-review-evidence="1"[^>]*>\[1\]<', svg)
    assert re.search(r'data-review-evidence="2"[^>]*>\[2\]<', svg)
    legend = svg[svg.index("data-legend-strip") :]
    assert 'data-legend-evidence="1"' in legend
    assert "orders-api: infra/ecs.tf:40, services/orders/Dockerfile:1" in legend
    assert "Orders DB: infra/rds.tf:12" in legend


def test_a_card_is_wide_enough_for_its_corner_words() -> None:
    reset_ids()
    with Diagram("Wide", "d", slug="wide") as diagram:
        api = compute.AppService("api").replicas(3).quadrant("Infra HLD").status("unknown")
        _card(api)
    svg = render_project_svg(diagram.to_project())
    rect = re.search(r'data-node="api".*?<rect [^>]*width="(\d+)"', svg, re.S)
    words = re.findall(
        r'<text data-review-[a-z]+="[^"]*" x="([\d.]+)"[^>]*text-anchor="end">([^<]*)<', svg
    )
    left = min(float(x) - len(text) * 9 * 0.56 for x, text in words)
    x0 = float(re.search(r'data-node="api".*?<rect x="([\d.]+)"', svg, re.S).group(1))
    assert left - x0 >= 12 + 24, "the words stay clear of the icon lane"
    assert int(rect.group(1)) >= 128


def test_a_band_is_a_layer_tagged_with_its_quadrant() -> None:
    reset_ids()
    with Diagram("Bands", "d", slug="bands", direction="down") as diagram:
        with Band("Edge", "infra-hld") as edge:
            Box("CDN")
        with Group("Async and data", "group").row():
            with Band("Data", "Infra HLD"):
                Box("DB")
    assert edge.name == "Edge · Infra HLD"
    assert edge.attributes["tags"] == {"quadrant": "Infra HLD"}
    assert edge.attributes["flow"] == "row" and edge.attributes["arrange"] == "manual"
    assert "Edge · Infra HLD" in render_project_svg(diagram.to_project())
    with pytest.raises(ValueError, match="quadrant is one of"):
        Band("Edge", "Infra MLD")


def test_quadrants_draw_the_two_by_two_to_fill() -> None:
    reset_ids()
    with Diagram("Grid", "d", slug="grid") as diagram:
        with Quadrants() as q:
            with q.infra_hld:
                Box("Load balancer")
            with q.app_lld:
                Box("PlaceOrder")
    names = [e.name for e in diagram.to_project().topology.walk()]
    assert names.index("Infrastructure") < names.index("Application")
    for quadrant in ("Infra HLD", "Infra LLD", "App HLD", "App LLD"):
        assert any(name.startswith(f"{quadrant} · ") for name in names)
    assert q.app_lld.attributes["tags"] == {"quadrant": "App LLD"}
    assert names.index("Load balancer") < names.index("PlaceOrder")


def test_a_gap_drawn_as_a_glyph_is_outlined_dashed() -> None:
    reset_ids()
    with Diagram("Gap", "d", slug="gap", display="icon") as diagram:
        networking.RateLimiter("Rate limit").gap()
    svg = render_project_svg(diagram.to_project())
    assert re.search(r'<rect data-gap=""[^>]*stroke-dasharray', svg)


def _flow_project(**marks):
    reset_ids()
    with Diagram("Flow", "d", slug="flow") as diagram:
        lb = networking.GenericLoadBalancer("LB").quadrant("Infra HLD")
        api = compute.AppService("api")
        db = databases.GenericDatabase("db")
        for key, value in marks.items():
            getattr(api, key)(*value) if isinstance(value, tuple) else getattr(api, key)(value)
        lb >> Edge("HTTPS", step=1) >> api
        api >> Edge("SQL", step=2) >> db
        api >> Edge("queue", dashed=True) >> compute.Worker("w")
    return diagram.to_project()


def test_a_server_on_the_numbered_flow_that_runs_once_is_flagged() -> None:
    assert "single-point-of-failure" in RULES
    found = {
        f.name for f in diagram_findings(_flow_project()) if f.rule == "single-point-of-failure"
    }
    # the load balancer is the provider's to keep up; the worker is off the flow
    assert found == {"api", "db"}
    message = next(f.message for f in diagram_findings(_flow_project()) if f.name == "api")
    assert "step 1" in message and '.status("spof")' in message


@pytest.mark.parametrize(
    "marks",
    [{"replicas": 3}, {"status": "spof"}, {"status": "n/a"}, {"status": "missing"}],
)
def test_copies_or_a_judgement_clear_the_flag(marks) -> None:
    unmarked = diagram_findings(_flow_project(**marks))
    assert all(f.rule != "single-point-of-failure" or f.name != "api" for f in unmarked)
    found = {f.name for f in diagram_findings(_flow_project(**marks))}
    assert "api" not in found


def test_a_standby_or_a_twin_in_another_zone_clears_the_flag() -> None:
    reset_ids()
    with Diagram("Twins", "d", slug="twins") as diagram:
        with Group("Zone a", "group"):
            a = compute.AppService("api").quadrant("App HLD")
            db = databases.GenericDatabase("db")
        with Group("Zone b", "group"):
            compute.AppService("api")
            standby = databases.GenericDatabase("db replica").state("standby")
        a >> Edge("SQL", step=1) >> db
        db >> Edge("replica") >> standby
    assert not [
        f for f in diagram_findings(diagram.to_project()) if f.rule == "single-point-of-failure"
    ]


@pytest.mark.parametrize("example", ["system_design_overview", "system_design_quadrants"])
def test_the_examples_draw_and_carry_their_marks(example: str) -> None:
    namespace = runpy.run_path(str(ROOT / "examples" / f"{example}.py"))
    svg = render_project_svg(namespace["diagram"].to_project())
    assert "<svg" in svg
    if example == "system_design_overview":
        assert svg.count("data-review-evidence=") == 4
        assert not [
            f
            for f in diagram_findings(namespace["diagram"].to_project())
            if f.rule == "single-point-of-failure"
        ]


def test_only_a_review_picture_is_read_for_single_points() -> None:
    reset_ids()
    with Diagram("Pipeline", "d", slug="pipeline") as diagram:
        build = compute.Worker("build")
        registry = databases.GenericDatabase("registry")
        build >> Edge("push", step=1) >> registry
    assert not diagram_findings(diagram.to_project())
