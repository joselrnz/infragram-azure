"""A system-design review drawn as a picture: the shop's infrastructure
high-level view on Azure, every card tagged with its quadrant and marked with
what the review found.

The system-design plugin's views draw each box with its quadrant of the 2x2
(Infra HLD, Infra LLD, App HLD, App LLD) and a status from the review
(present, partial, risk, spof, missing, unknown, n/a). ``.quadrant()`` and
``.status()`` draw both in plain text on the card; ``.gap()`` draws a tier
the flows need that nobody built as a dashed, unfilled card; and the legend
says what each mark means. People are drawn as a stadium and systems outside
the one drawn as a double-bordered box, as a context view draws them. Solid
wires are synchronous, dashed ones asynchronous.

    infragram-azure compose examples/system_design_review.py \
        --formats template,html,svg,png,mermaid --output-dir dist
"""

from __future__ import annotations

from pathlib import Path

from infragram.author import Diagram, Edge
from infragram.nodes import Box
from infragram.nodes.azure import (
    databases,
    integration,
    management_governance as governance,
    networking,
    other,
)
from infragram.nodes.frames import azure

with Diagram(
    "Shop: infrastructure review",
    "The shop's Infra HLD as the review found it: Front Door in front of an "
    "Application Gateway, the orders API in two zones, PostgreSQL with a standby, "
    "and email sent from a queue. Each card carries its quadrant and what the "
    "review found.",
    slug="system-design-review",
    direction="down",
    legend=[("solid", "sync call"), ("dashed", "async message")],
) as diagram:
    customer = Box("Customer", "web and mobile").shape("stadium").quadrant("App HLD")
    with azure.Subscription("Shop production"):
        with azure.Region("West Europe").column():
            edge = networking.FrontDoorAndCDNProfiles("Front Door + WAF", "TLS, managed rules")
            edge.quadrant("Infra HLD").status("present")
            limit = Box("Rate limit", "per key, 429 + Retry-After").quadrant("Infra HLD").gap()
            gateway = networking.ApplicationGateways("Application Gateway", "probe /healthz")
            gateway.quadrant("Infra LLD").status("partial")
            with azure.VNet("vnet-shop 10.20.0.0/16").row():
                with azure.Zone("Zone 1").column():
                    api_a = other.WorkerContainerApp("orders-api", "2 replicas")
                    api_a.quadrant("App HLD").status("present")
                    db = databases.AzureDatabasePostgreSQLServer(
                        "PostgreSQL primary", "PITR 7 days"
                    )
                    db.quadrant("Infra HLD").status("present")
                with azure.Zone("Zone 2").column():
                    api_b = other.WorkerContainerApp("orders-api", "1 replica")
                    api_b.quadrant("App HLD").status("present")
                    standby = databases.AzureDatabasePostgreSQLServer(
                        "PostgreSQL standby", "zone-redundant HA"
                    ).state("standby")
                    standby.quadrant("Infra HLD").status("present")
            with azure.ResourceGroup("rg-shared").row():
                vault = governance.RecoveryServicesVaults("Backup vault", "immutable")
                vault.quadrant("Infra HLD").status("unknown")
                queue = integration.AzureServiceBus("email queue", "no dead-letter alert")
                queue.quadrant("App HLD").status("partial")
                cache = databases.AzureManagedRedis("Session cache", "one node")
                cache.quadrant("Infra HLD").status("spof")
    payments = Box("Payments provider", "hosted checkout").shape("external").quadrant("App HLD")

    customer >> Edge("HTTPS", step=1) >> edge
    edge >> Edge("forward", step=2) >> limit
    limit >> Edge("HTTPS", step=3) >> gateway
    gateway >> Edge("HTTP") >> api_a
    gateway >> Edge("HTTP") >> api_b
    api_a >> Edge("SQL") >> db
    db >> Edge("replica") >> standby
    api_a >> Edge("OrderPlaced", dashed=True) >> queue
    api_b >> Edge() >> cache
    db >> Edge("backups", dashed=True) >> vault
    api_a >> Edge("authorize", step=4) >> payments


if __name__ == "__main__":
    print(diagram.export(Path("dist"), formats=("template", "html", "svg", "png", "mermaid")).html)
