"""The system-design plugin's request-flow view as a sequence diagram: one
order placed through every layer, each participant tagged with its quadrant
of the 2x2, then the payment call's failure path (a timeout, retries with
jitter, a degraded answer).

    infragram sequence examples/system_design_request_flow.py --formats svg,png,mermaid,json

``Call`` waits for its answer (a filled head), ``Send`` does not (an open
head), ``Reply`` answers (dashed); ``with s.loop(...)``, ``s.alt`` with
``s.otherwise``, ``s.opt``, ``s.par`` with ``s.also``, ``s.critical`` and
``s.break_`` group what is written inside them.
"""

from __future__ import annotations

from infragram.nodes.infragram import (
    compute,
    databases,
    identity,
    integration,
    networking,
    security,
)
from infragram.sequence import Call, Reply, Send, Sequence

with Sequence(
    "Place an order",
    "One POST /orders through every layer, each participant tagged with its quadrant, "
    "and what happens when the payment provider is slow.",
    slug="system-design-request-flow",
) as s:
    client = s.participant(
        "Client", quadrant="App LLD", kind="actor", detail="web app", icon=identity.PublicUser
    )
    edge = s.participant("CDN / WAF", quadrant="Infra HLD", icon=security.WAF)
    lb = s.participant("Load balancer", quadrant="Infra LLD", icon=networking.GenericLoadBalancer)
    handler = s.participant("Orders handler", quadrant="App LLD", icon=integration.RequestHandler)
    use_case = s.participant(
        "PlaceOrder", quadrant="App LLD", detail="use case", icon=compute.UseCase
    )
    repo = s.participant(
        "OrderRepository", quadrant="App HLD", detail="port", icon=integration.Port
    )
    db = s.participant(
        "Postgres",
        quadrant="Infra HLD",
        kind="database",
        detail="adapter + primary",
        icon=databases.BrandPostgres,
    )
    pay = s.participant(
        "Payments",
        quadrant="App HLD",
        kind="external",
        detail="provider",
        icon=integration.PaymentGateway,
    )

    client >> Call("POST /orders, Idempotency-Key", step=1) >> edge
    edge >> Call("forward, rate limited", step=2) >> lb
    lb >> Call("to a healthy target", step=3) >> handler
    handler >> Call("validated command", step=4) >> use_case
    use_case >> Call("save order + outbox event", step=5) >> repo
    repo >> Call("INSERT in one transaction", step=6) >> db
    db >> Reply("committed") >> repo
    repo >> Reply("order id") >> use_case
    with s.loop("up to 3 tries, backoff with jitter"):
        use_case >> Call("authorize, 3 s timeout") >> pay
        with s.alt("answered"):
            pay >> Reply("authorized") >> use_case
        with s.otherwise("timed out"):
            use_case >> Call("wait 200-800 ms") >> use_case
    with s.opt("still no answer after 3 tries"):
        use_case >> Send("PaymentPending event") >> repo
        s.note(use_case, "degraded: the order is kept,\npayment retried from the outbox")
    use_case >> Reply("201 Created or 202 Accepted") >> handler
    handler >> Reply("201, within the 3 s budget") >> client
    s.note(client, "timeout budget 3 s at the client,\nshorter at each layer inward", to=edge)
