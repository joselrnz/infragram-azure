"""The system-design plugin's low-level class view: how the orders module
is built. The use case depends on ports (interfaces the application owns);
infrastructure adapters implement them; the domain model holds its rules.

    infragram classes examples/system_design_classes.py --formats svg,png,mermaid,json
"""

from __future__ import annotations

from infragram.uml import ClassDiagram

with ClassDiagram(
    "Orders module",
    "PlaceOrder depends on ports the application owns; adapters in the infrastructure layer "
    "implement them, so the domain never imports a cloud SDK.",
    slug="system-design-classes",
) as d:
    use_case = d.cls(
        "PlaceOrderUseCase",
        methods=["+execute(cmd: PlaceOrderCommand) OrderId"],
        quadrant="App LLD",
    )
    repo = d.interface(
        "OrderRepository",
        methods=["+save(order: Order)", "+get(id: OrderId) Order"],
        quadrant="App HLD",
    )
    payments = d.interface(
        "PaymentAuthorizer",
        methods=["+authorize(order: OrderId, amount: Money, key: IdempotencyKey)"],
        quadrant="App HLD",
    )
    events = d.interface(
        "EventPublisher", methods=["+publish(event: OrderPlaced)"], quadrant="App HLD"
    )
    order = d.cls(
        "Order",
        attributes=["-id: OrderId", "-lines: list[OrderLine]", "-status: OrderStatus"],
        methods=["+place()", "+total() Money"],
        quadrant="App LLD",
    )
    line = d.cls("OrderLine", attributes=["-sku: Sku", "-quantity: int", "-price: Money"])
    postgres = d.cls(
        "PostgresOrderRepository", methods=["+save(order: Order)"], quadrant="Infra LLD"
    )
    stripe = d.cls("StripePaymentAuthorizer", methods=["+authorize(...)"], quadrant="Infra LLD")
    outbox = d.cls(
        "OutboxEventPublisher", methods=["+publish(event: OrderPlaced)"], quadrant="Infra LLD"
    )

    use_case.depends(repo)
    use_case.depends(payments)
    use_case.depends(events)
    use_case.uses(order, "creates")
    order.owns(line, "1..*")
    postgres.implements(repo)
    stripe.implements(payments)
    outbox.implements(events)
