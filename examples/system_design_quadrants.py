"""The system-design 2x2 as a picture: Infrastructure above Application,
high-level beside low-level design, with what each quadrant holds for one
system. ``Quadrants()`` draws the four frames, captioned with the question
each answers; fill each with ``with q.infra_hld:`` and so on.

    python skills/infragram-architect/scripts/infragram.py compose examples/system_design_quadrants.py \
        --formats template,html,svg,png --output-dir dist
"""

from __future__ import annotations

from pathlib import Path

from infragram.author import Diagram
from infragram.nodes import Box, Quadrants
from infragram.nodes.infragram import compute, databases, devops, integration, networking

with Diagram(
    "Shop: the four quadrants",
    "What the shop's design says at each level: the environment and how each part is "
    "defined, how the software is split and how each module is built.",
    slug="system-design-quadrants",
) as diagram:
    with Quadrants("Shop design") as q:
        with q.infra_hld:
            networking.GenericLoadBalancer("Load balancer", "2 zones")
            databases.GenericDatabase("Postgres", "primary + standby")
        with q.infra_lld:
            devops.CICDPipeline("Pipeline", "plan, staging, canary")
            Box("api-service module", "image_tag, replicas, cpu_threshold")
        with q.app_hld:
            compute.AppService("Orders", "owns orders schema")
            integration.PubsubTopic("OrderPlaced", "via outbox")
        with q.app_lld:
            compute.UseCase("PlaceOrder", "validate, save, publish")
            integration.Port("OrderRepository", "implemented by Postgres adapter")


if __name__ == "__main__":
    print(diagram.export(Path("dist"), formats=("template", "html", "svg", "png")).html)
