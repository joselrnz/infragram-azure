"""The orders module's schema: what it owns, its keys, and how many of each
row stand behind another. The outbox table is written in the same
transaction as the order, so the OrderPlaced event cannot be lost.

    infragram erd examples/system_design_schema.py --formats svg,png,mermaid,json
"""

from __future__ import annotations

from infragram.uml import ERDiagram

with ERDiagram(
    "Orders schema",
    "Owned by the orders module (no other module writes these tables); the outbox row is "
    "written with the order in one transaction.",
    slug="system-design-schema",
) as d:
    customer = d.entity(
        "customer",
        [("uuid", "id", "PK"), ("text", "email", "UK"), ("timestamptz", "created_at")],
    )
    order = d.entity(
        "order",
        [
            ("uuid", "id", "PK"),
            ("uuid", "customer_id", "FK"),
            ("text", "status"),
            ("bigint", "total_cents"),
            ("text", "idempotency_key", "UK"),
            ("int", "version"),
        ],
    )
    line = d.entity(
        "order_line",
        [
            ("uuid", "order_id", "PK, FK"),
            ("int", "line_no", "PK"),
            ("text", "sku", "FK"),
            ("int", "quantity"),
        ],
    )
    product = d.entity(
        "product", [("text", "sku", "PK"), ("text", "name"), ("bigint", "price_cents")]
    )
    payment = d.entity(
        "payment",
        [
            ("uuid", "id", "PK"),
            ("uuid", "order_id", "FK"),
            ("text", "provider_ref", "UK"),
            ("text", "state"),
        ],
    )
    outbox = d.entity(
        "outbox_event",
        [
            ("bigserial", "id", "PK"),
            ("uuid", "order_id", "FK"),
            ("text", "type"),
            ("jsonb", "payload"),
        ],
    )

    customer.relates(order, "places", ends=("one", "zero-or-more"))
    order.relates(line, "contains", ends=("one", "one-or-more"))
    product.relates(line, "appears in", ends=("one", "zero-or-more"))
    order.relates(payment, "paid by", ends=("one", "zero-or-more"))
    order.relates(outbox, "announced by", ends=("one", "one-or-more"), weak=True)
