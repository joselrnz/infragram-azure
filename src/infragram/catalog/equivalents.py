"""The same building block on each platform.

A design drawn on AWS often has to be shown on Azure, Google Cloud or on
premises, and a reviewer asks "what is this on the other side?". The table
in ``assets/catalog/equivalents.json`` answers it for the building blocks a
system design names (CDN, WAF, API gateway, load balancer, Kubernetes,
managed containers, functions, relational database, cache, queue, pub/sub,
stream, secrets, keys, identity, monitoring, tracing, backup, DR, chaos
testing, NAT, DNS...): per column -- the shared library's neutral part, AWS,
Azure, Google Cloud, on premises -- the catalog components that draw it, the
usual one first.

    >>> block = block_of("aws:simple-queue-service")
    >>> block.id, block.components["azure"][0]
    ('queue', 'azure:azure-service-bus')

``infragram find --same-as <class or id>`` prints a row as import lines.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache

from ..paths import skill_assets

__all__ = ["COLUMNS", "Block", "block_of", "blocks", "equivalents"]

#: The columns every block names, in the order the table lists them.
COLUMNS = ("generic", "aws", "azure", "gcp", "onprem")


@dataclass(frozen=True, slots=True)
class Block:
    """One building block and the components that draw it on each platform."""

    id: str
    name: str
    #: Where it sits on the stack: Edge, Ingress, Compute, Data, Async...
    layer: str
    #: column -> qualified component ids (``provider:service-id``), usual first
    components: dict[str, tuple[str, ...]]

    def first(self, column: str) -> str | None:
        """The usual component on that platform, or None when it has none."""
        found = self.components.get(column, ())
        return found[0] if found else None


@cache
def blocks() -> tuple[Block, ...]:
    """Every block in the table, in its order."""
    data = json.loads((skill_assets() / "catalog" / "equivalents.json").read_text("utf-8"))
    out = []
    for row in data["blocks"]:
        components = {column: tuple(row["components"].get(column, ())) for column in COLUMNS}
        out.append(Block(row["id"], row["name"], row["layer"], components))
    return tuple(out)


def block_of(qualified_id: str) -> Block | None:
    """The block a component draws (by ``provider:service-id``, or a block's
    own id), or None when the table does not name it. A component in two
    blocks (Key Vault holds secrets and keys) answers with the first."""
    wanted = qualified_id.strip().casefold()
    for block in blocks():
        if block.id == wanted:
            return block
        if any(wanted in ids for ids in block.components.values()):
            return block
    return None


def equivalents(qualified_id: str, column: str) -> tuple[str, ...]:
    """The components that draw the same block on ``column`` (``aws``,
    ``azure``, ``gcp``, ``onprem`` or ``generic``), usual first; empty when
    the table does not name the component or the platform has none."""
    if column not in COLUMNS:
        raise ValueError(f"unknown column {column!r}; use one of {', '.join(COLUMNS)}")
    block = block_of(qualified_id)
    return block.components[column] if block else ()
