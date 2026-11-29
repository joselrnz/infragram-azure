"""Five disaster recovery strategies on Azure, across the same two regions.

Every row draws the same estate: users reach Azure Front Door, which sends them
to Region A, the primary, where three app servers (one VM scale set's
instances) and an Azure SQL database serve traffic. What changes from row to
row is how much of Region B is already running, and that decides how long a
recovery takes (RTO), how much data it may lose (RPO) and what the standby
costs. The panel on each row's right says so, with the cost as a scale of five.

A component that is not serving says so with ``.state()``: ``standby`` is
running without traffic (a geo-replica, a scaled-down scale set), ``off`` is
there but not running until a failover starts it, and both draw their artwork
faint. The legend shows a server at each strength beside the wires. The rows
are alike, so they lay out as a table: every row has its label, Front Door,
its regions and its panel in the same columns.

Through the skill's launcher, from the plugin folder::

    python skills/infragram-azure/scripts/infragram.py compose examples/azure_dr_strategies.py \\
        --formats template,html,svg,png --output-dir dist
"""

from __future__ import annotations

from dataclasses import dataclass

from infragram.author import Diagram, Edge
from infragram.nodes import Box, Element, Group, infragram as shared
from infragram.nodes.azure import compute, databases, management_governance as governance
from infragram.nodes.azure.networking import FrontDoorAndCDNProfiles
from infragram.nodes.frames import azure as az


@dataclass(frozen=True)
class Strategy:
    name: str
    meaning: str
    #: Region B's title, and the state of each of its three app servers
    region_b: str
    servers: tuple[str, str, str]
    #: what holds the data in Region B ("backups" or "database"), and its state
    data: str
    data_state: str
    #: the wire between the two regions' data, and whether it runs both ways
    copy: str
    both: bool
    rto: str
    rpo: str
    cost: int
    #: the trade-off, a line each
    says: tuple[str, str]


# One strategy a block, in the order of the fields above.
# fmt: off
STRATEGIES = (
    Strategy(
        "Backup & Restore", "Region B only keeps backups",
        "Region B · backups only", ("off", "off", "off"), "backups", "standby",
        "geo-redundant backups", False, "hours", "hours", 1,
        ("Cheapest. Rebuild B from code,", "then restore the last backup."),
    ),
    Strategy(
        "Pilot Light", "Data copied, app tier off",
        "Region B · data only", ("off", "off", "off"), "database", "standby",
        "geo-replication", False, "tens of minutes", "minutes", 2,
        ("The data is always current; the", "scale set starts at failover."),
    ),
    Strategy(
        "Warm Standby", "A small copy always runs",
        "Region B · scaled down", ("standby", "off", "off"), "database", "standby",
        "geo-replication", False, "minutes", "seconds", 3,
        ("One server runs. Scale the set", "out, then move the traffic."),
    ),
    Strategy(
        "Active-Passive", "A full copy waits, idle",
        "Region B · full, idle", ("standby", "standby", "standby"), "database", "standby",
        "geo-replication", False, "about a minute", "seconds", 4,
        ("Nothing to scale. Health probes", "fail over the failover group."),
    ),
    Strategy(
        "Active-Active", "Both regions serve users",
        "Region B · live", ("live", "live", "live"), "database", "live",
        "multi-region writes", True, "near zero", "near zero", 5,
        ("No failover step, but writes in", "two regions need conflict rules."),
    ),
)
# fmt: on

#: What a server's detail line says in each state.
SAYS = {"live": "serving", "standby": "standby", "off": "off"}


with Diagram(
    "Five disaster recovery strategies on Azure",
    "Same two regions; what changes is how much of Region B is already running.",
    slug="azure-dr-strategies",
    direction="down",
    legend=[
        ("solid", "traffic"),
        ("dashed", "failover route"),
        ("dotted", "replication / backup"),
        ("state:live", "serving traffic"),
        ("state:standby", "running, standby"),
        ("state:off", "off until failover"),
    ],
) as diagram:
    for number, strategy in enumerate(STRATEGIES, start=1):
        with Group(f"{number} · {strategy.name}").row().keep_order():
            Box(strategy.meaning)
            users = shared.identity.PublicUsers("Users", "everywhere")
            front_door = FrontDoorAndCDNProfiles("Front Door", "health probes")
            # Region B under Region A, its data under A's, so the copy
            # between them is a short wire down and the routes into each
            # region leave Front Door apart
            with az.Cloud("Azure").column().keep_order():
                with az.Region("Region A · primary").row().keep_order() as region_a:
                    for _ in range(3):
                        compute.VirtualMachine("App server", "serving")
                    data_a: Element
                    if strategy.both:
                        # Azure SQL's geo-replicas are readable but only the
                        # primary takes writes, so two regions that both serve
                        # writes need a database that accepts them in each:
                        # Cosmos DB with multi-region writes, its conflicts
                        # resolved by a policy (last writer wins by default).
                        data_a = databases.AzureCosmosDB("Cosmos DB", "multi-region writes")
                    else:
                        data_a = databases.SQLDatabase("Azure SQL", "primary")
                with az.Region(strategy.region_b).row().keep_order() as region_b:
                    for state in strategy.servers:
                        compute.VirtualMachine("App server", SAYS[state]).state(state)
                    data_b: Element
                    if strategy.data == "backups":
                        data_b = governance.RecoveryServicesVaults("Azure Backup", "vault · GRS")
                    elif strategy.both:
                        data_b = databases.AzureCosmosDB("Cosmos DB", "multi-region writes")
                    else:
                        data_b = databases.SQLDatabase("Azure SQL", "geo-replica")
                    data_b.state(strategy.data_state)
            (
                Box("Recovery")
                .section("RTO", strategy.rto)
                .section("RPO", strategy.rpo, beside=True)
                .section("Cost", meter=(strategy.cost, 5))
                .section("", *strategy.says)
            )
        users >> front_door
        # a wire to a frame is written with an Edge: front_door >> frame would nest it
        front_door >> Edge() >> region_a
        if strategy.both:
            front_door >> Edge() >> region_b
        else:
            front_door >> Edge("failover", kind="dashed") >> region_b
        data_a >> Edge(strategy.copy, kind="dotted", both=strategy.both) >> data_b
