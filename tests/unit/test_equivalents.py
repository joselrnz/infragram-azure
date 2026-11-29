"""The provider equivalence table and the application parts it leans on.

A design shown on another platform needs "what is this on the other side?"
answered from the catalog, not from memory: every id the table names must be
a component the catalog draws, every row must say its layer, and
``infragram find --same-as`` must print the row as classes to import. The
system-design plugin's application parts (service, worker, BFF, handler,
use case, domain model, port, adapter, topic, dead-letter queue, outbox,
saga, scheduler, rate limiter, circuit breaker, bulkhead, retry policy,
timeout budget, connection pooler, schema registry, feature flags, DDoS
protection, API gateway) are shared primitives with their own glyphs.
"""

from __future__ import annotations

import json

import pytest

from infragram.catalog import SHARED_PRIMITIVE_SPECS
from infragram.catalog.components import primitive_icon_svg
from infragram.catalog.equivalents import COLUMNS, block_of, blocks, equivalents
from infragram.catalog.find import node_classes
from infragram.nodes import infragram as shared

APPLICATION_PARTS = {
    "app-service": shared.compute.AppService,
    "worker": shared.compute.Worker,
    "bff": shared.integration.BFF,
    "api-gateway": shared.networking.APIGateway,
    "request-handler": shared.integration.RequestHandler,
    "use-case": shared.compute.UseCase,
    "domain-model": shared.compute.DomainModel,
    "port": shared.integration.Port,
    "adapter": shared.integration.Adapter,
    "pubsub-topic": shared.integration.PubsubTopic,
    "dead-letter-queue": shared.integration.DeadLetterQueue,
    "outbox": shared.integration.Outbox,
    "saga": shared.integration.Saga,
    "scheduler": shared.devops.Scheduler,
    "rate-limiter": shared.networking.RateLimiter,
    "circuit-breaker": shared.integration.CircuitBreaker,
    "bulkhead": shared.compute.Bulkhead,
    "retry-policy": shared.integration.RetryPolicy,
    "timeout-budget": shared.integration.TimeoutBudget,
    "connection-pooler": shared.databases.ConnectionPooler,
    "schema-registry": shared.integration.SchemaRegistry,
    "feature-flags": shared.devops.FeatureFlags,
    "ddos-protection": shared.security.DdosProtection,
}


def _drawn_ids() -> set[str]:
    return {f"{hit.library}:{hit.icon}" for hit in node_classes() if hit.icon and not hit.frame}


@pytest.mark.parametrize("service_id", sorted(APPLICATION_PARTS))
def test_each_application_part_is_a_shared_primitive_with_its_own_glyph(service_id: str) -> None:
    spec = next(spec for spec in SHARED_PRIMITIVE_SPECS if spec.service_id == service_id)
    assert service_id == APPLICATION_PARTS[service_id].ICON
    svg = primitive_icon_svg(spec.icon_id).decode("utf-8")
    assert svg.startswith("<svg") and 'viewBox="0 0 24 24"' in svg
    assert spec.aliases, "an architect finds it by the words they use"


def test_the_new_glyphs_are_not_shared_with_older_parts() -> None:
    new = {spec.icon_id for spec in SHARED_PRIMITIVE_SPECS if spec.service_id in APPLICATION_PARTS}
    older = {
        spec.icon_id for spec in SHARED_PRIMITIVE_SPECS if spec.service_id not in APPLICATION_PARTS
    }
    # the API gateway keeps the gallery's gateway door, which no older part draws
    assert new & older <= {"gateway"}


def test_every_id_in_the_table_is_a_component_the_catalog_draws() -> None:
    drawn = _drawn_ids()
    missing = sorted(
        cid
        for block in blocks()
        for column, ids in block.components.items()
        if column in ("generic", "azure")  # the libraries this copy ships
        for cid in ids
        if cid not in drawn
    )
    assert not missing, missing


def test_every_block_names_its_layer_and_every_column() -> None:
    ids = [block.id for block in blocks()]
    assert len(ids) == len(set(ids)) >= 20
    for block in blocks():
        assert block.layer and block.name
        assert set(block.components) == set(COLUMNS)
        assert any(block.components[c] for c in ("aws", "azure", "gcp")), block.id


def test_a_component_finds_its_block_and_its_counterparts() -> None:
    assert block_of("aws:simple-queue-service").id == "queue"
    assert equivalents("aws:simple-queue-service", "azure")[0] == "azure:azure-service-bus"
    assert equivalents("azure:key-vaults", "aws") == ("aws:secrets-manager",)
    assert block_of("load-balancer").first("onprem") == "onprem:network-haproxy"
    assert block_of("aws:not-a-thing") is None
    with pytest.raises(ValueError, match="unknown column"):
        equivalents("aws:lambda", "mars")


def test_find_same_as_prints_the_row_as_imports(capsys: pytest.CaptureFixture[str]) -> None:
    from infragram.cli.user.find import main

    assert main(["--same-as", "AzureServiceBus", "--json"]) == 0
    row = json.loads(capsys.readouterr().out)
    assert row["block"] == "queue" and row["layer"] == "Async"
    assert row["columns"]["azure"][0]["class"] == "AzureServiceBus"
    assert row["columns"]["generic"][0]["class"] == "MessageQueue"
    assert main(["--same-as", "not-a-thing"]) == 1
