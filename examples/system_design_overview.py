"""The system-design plugin's layered overview: the stack top to bottom, one
band per layer, each tagged with its quadrant, and every card saying how many
copies run, what the review found and which file proves it is there.

``Band(name, quadrant)`` is a horizontal layer; ``.deployment()`` writes the
deployment view's facts (copies, zones, scaling signal, bounds) as the card's
detail and draws ``×3`` beside its tag; ``.evidence()`` gives the card a
footnote the legend resolves to files. ``check:policy`` flags a server or
data store on the numbered flow that runs once (``single-point-of-failure``).

    python skills/infragram-architect/scripts/infragram.py compose examples/system_design_overview.py \
        --formats template,html,svg,png,mermaid --output-dir dist
"""

from __future__ import annotations

from pathlib import Path

from infragram.author import Diagram, Edge
from infragram.nodes import Band, Box, Group
from infragram.nodes.infragram import (
    compute,
    databases,
    integration,
    networking,
    security,
    web,
)

with Diagram(
    "Shop: layered overview",
    "The shop's stack as the review found it, one band per layer: what runs, how many "
    "copies, what the review found and the file that proves each card.",
    slug="system-design-overview",
    direction="down",
    legend=[("solid", "sync call"), ("dashed", "async message")],
) as diagram:
    with Band("Clients", "App LLD"):
        browser = web.BrowserClient("Web app", "Next.js").status("present")
        browser.evidence("web/package.json:12")
    with Band("Edge", "Infra HLD"):
        waf = security.WAF("WAF", "managed rules").status("present").evidence("infra/edge.tf:8")
        limit = networking.RateLimiter("Rate limit", "per key").gap()
    with Band("Services", "App HLD"):
        api = compute.AppService("orders-api", "Container Apps").quadrant("App HLD")
        api.deployment(replicas=3, zones=2, scale_on="requests per target", minimum=3, maximum=10)
        api.status("present").evidence("infra/container_app.tf:40")
    with Group("Async and data", "group").row():
        with Band("Async", "App HLD"):
            queue = integration.MessageQueue("email queue", "Service Bus").status("partial")
            dlq = integration.DeadLetterQueue("dead letters", "not set up").gap()
        with Band("Data", "Infra HLD"):
            db = databases.GenericDatabase("Orders DB", "Postgres, zone-redundant").replicas(2)
            db.status("present").evidence("infra/postgres.tf:12")
            cache = databases.GenericCache("Sessions", "one node").status("spof")
    payments = Box("Payments provider").shape("external")

    browser >> Edge("HTTPS", step=1) >> waf
    waf >> Edge("forward", step=2) >> limit
    limit >> Edge("HTTPS", step=3) >> api
    api >> Edge("SQL", step=4) >> db
    api >> Edge("OrderPlaced", dashed=True) >> queue
    queue >> Edge("after 5 tries", dashed=True) >> dlq
    api >> Edge("sessions") >> cache
    api >> Edge("authorize", step=5) >> payments


if __name__ == "__main__":
    print(diagram.export(Path("dist"), formats=("template", "html", "svg", "png", "mermaid")).html)
