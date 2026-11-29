"""An AI platform on Azure: Container Apps behind Front Door, an assistant loop on Foundry.

The same platform the full edition draws on AWS (ECS on Fargate behind
CloudFront, Claude on Bedrock), built from Azure services. Merchants and two
MCP clients, Claude and ChatGPT, reach one Front Door Premium profile; the API
runs in an internal Container Apps environment that Front Door reaches over
Private Link. What the drawing has to make legible:

* the only public surface is Front Door: two endpoints (the landing site, and
  the app with its API) behind one WAF policy, Azure DNS pointing at both;
* the app tier scales on Service Bus queues, one subscription of work per
  app, with dead-lettering built in, and cron jobs replace a scheduler;
* the assistant loop inside the API keeps its threads in PostgreSQL and asks
  Claude Haiku on Microsoft Foundry through a private endpoint;
* everything outside Azure -- AI engines, sign-in, billing, alerts -- is
  reached through one NAT gateway, so the platform has one outbound address.

Run from any directory::

    PYTHONPATH="<plugin root>/src" python -m infragram compose \\
        examples/azure_ai_platform.py --formats template,html,svg,png \\
        --display both --output-dir dist
"""

from __future__ import annotations

from pathlib import Path

from infragram.author import Diagram, Edge
from infragram.nodes import Group, infragram as shared, logos
from infragram.nodes.azure import (
    ai_machine_learning as ai,
    app_services,
    containers,
    databases,
    identity,
    integration,
    management_governance as governance,
    monitor,
    networking as net,
    other,
    security,
    storage,
)
from infragram.nodes.frames import azure as az

SLUG = "azure-ai-platform"
TITLE = "AI platform on Azure"
DESCRIPTION = (
    "Merchants and MCP clients reach one Front Door Premium profile; the API runs "
    "in an internal Container Apps environment reached over Private Link, queues "
    "work in Service Bus, keeps threads in PostgreSQL and asks Claude Haiku on "
    "Microsoft Foundry through a private endpoint. Outside AI engines, sign-in, "
    "billing and alerts are reached through one NAT gateway."
)

with Diagram(TITLE, DESCRIPTION, slug=SLUG) as diagram:
    with Group("Clients").column().keep_order():
        users = shared.identity.PublicUsers("Merchant, agency", "browser")
        with Group("MCP clients").row().keep_order() as mcp_clients:
            shared.ai_machine_learning.BrandClaude("Claude", "MCP client")
            shared.ai_machine_learning.BrandOpenAI("ChatGPT", "MCP client")
        gitlab = shared.devops.CICDPipeline("GitLab CI", "build and deploy")

    with az.Subscription("Production subscription").row().keep_order():
        with Group("Global edge").column().keep_order():
            fd_landing = net.FrontDoorAndCDNProfiles("Front Door", "landing endpoint")
            fd_app = net.FrontDoorAndCDNProfiles("Front Door Premium", "app + API · SPA rewrite")
            waf = net.WebApplicationFirewallPoliciesWAF("WAF policy", "both endpoints")
            dns = net.DNSZones("Azure DNS", "zone")

        with az.Region("East US 2").column().keep_order():
            with Group("Static sites").row().keep_order():
                site_landing = storage.StorageAccounts("Static website", "landing (static export)")
                site_web = storage.StorageAccounts("Static website", "web app (SPA)")

            with az.VNet("VNet · zone-redundant").column().keep_order():
                with Group("Outbound").row():
                    nat = net.NAT("NAT gateway", "zone-redundant public IP")

                with az.Subnet("snet-apps · Container Apps").row().keep_order():
                    ingress = other.ContainerAppsEnvironments(
                        "Internal environment", "reached only through Front Door"
                    )
                    with Group("Container Apps · KEDA on Service Bus").row().keep_order():
                        api = other.WorkerContainerApp("api", "REST · SSE · MCP · 2+ replicas")
                        worker = other.WorkerContainerApp("worker", "5 queues · scales out")
                        catalog = other.WorkerContainerApp("catalog", "3 queues")
                        tracking = other.WorkerContainerApp("tracking", "1 queue")
                        jobs = other.WorkerContainerApp(
                            "Container Apps jobs", "cron 15 min · hourly · daily"
                        )

                with Group("Inside api").row().keep_order():
                    loop = (
                        shared.ai_machine_learning.BrandLanggraph("Assistant loop", "LangGraph")
                        .section("1 · Route the question", "small talk or task")
                        .section("2 · Load the thread", "Postgres checkpointer")
                        .section("3 · Call the model", "Claude Haiku on Foundry")
                        .section("4 · Write tools", "wait for the Confirm card")
                        .section("5 · Read tools", "reports, runs, app guide", beside=True)
                        .section("6 · Stream the answer", "SSE through Front Door, 15 s heartbeat")
                    )

                with az.Subnet("snet-postgres · delegated, no internet").row().keep_order():
                    postgres = databases.AzureDatabasePostgreSQLServer(
                        "PostgreSQL 17", "flexible server · RLS"
                    )
                    standby = databases.AzureDatabasePostgreSQLServer(
                        "Standby", "zone-redundant HA"
                    )

                with az.Subnet("snet-private-endpoints").row().keep_order():
                    pe_registry = other.PrivateEndpoints("Private endpoint", "ACR, Storage")
                    pe_foundry = other.PrivateEndpoints("Private endpoint", "Foundry")

            with Group("Regional services").row().keep_order():
                bus = (
                    integration.AzureServiceBus("Service Bus", "9 queues · built-in dead-letter")
                    .section("to worker", "5 queues")
                    .section("to catalog", "3 queues", beside=True)
                    .section("to tracking", "1 queue", beside=True)
                )
                foundry = ai.AIFoundry("Microsoft Foundry", "Claude Haiku: assistant, jobs")

            with Group("Shared services").row().keep_order():
                identity_mi = identity.ManagedIdentities(
                    "Managed identity", "user-assigned · GitLab OIDC"
                )
                registry = containers.ContainerRegistries("Container Registry", "images")
                vault = security.KeyVaults("Key Vault", "DB URLs, API keys")
                certs = app_services.AppServiceCertificates("Managed certificates", "Front Door")
                logs = monitor.LogAnalyticsWorkspacesMonitor("Azure Monitor", "Log Analytics")
                action_group = governance.Alerts("Action group", "webhook to Slack")
                insights = monitor.ApplicationInsightsMonitor(
                    "Application Insights", "traces, OpenTelemetry"
                )
                email = other.AzureCommunicationServices(
                    "Communication Services", "verify, reset email"
                )

    with Group("External services").column().keep_order() as external:
        openai = shared.ai_machine_learning.BrandOpenAI("OpenAI", "AI answers")
        perplexity = shared.ai_machine_learning.BrandPerplexity("Perplexity", "AI answers")
        gemini = shared.ai_machine_learning.BrandGemini("Gemini API", "AI answers")
        shopify = shared.web.BrandShopify("Shopify", "product catalog")
        google = shared.identity.BrandGoogle("Google Sign-In", "ID token check")
        turnstile = logos.devtools.Cloudflare("Cloudflare Turnstile", "bot check")
        slack = shared.integration.Slack("Slack", "alerts")
        stripe = shared.integration.BrandStripe("Stripe", "billing")

    users >> Edge("static") >> fd_landing
    users >> Edge("app + API") >> fd_app
    mcp_clients >> Edge("MCP") >> fd_app
    fd_landing >> Edge("static") >> site_landing
    fd_app >> Edge("static") >> site_web
    fd_app >> Edge("Private Link origin · /api*") >> ingress
    waf >> Edge("policy", dotted=True) >> fd_app
    dns >> Edge("CNAME", dotted=True) >> fd_app
    certs >> Edge("TLS", dotted=True) >> fd_app
    ingress >> api
    api >> Edge("runs", dotted=True) >> loop
    loop >> Edge("thread state") >> postgres
    api >> Edge("send") >> bus
    bus >> Edge("KEDA") >> worker
    bus >> catalog
    bus >> tracking
    postgres >> Edge("sync standby", dashed=True) >> standby
    loop >> Edge("Messages API") >> pe_foundry >> foundry
    pe_registry >> Edge("image pull", dotted=True) >> registry
    worker >> Edge("outbound HTTPS") >> nat
    nat >> Edge("HTTPS to engines, LLMs, partners") >> external
    gitlab >> Edge("OIDC · federated credential") >> identity_mi
    identity_mi >> Edge("push") >> registry
    logs >> Edge("alerts") >> action_group
    action_group >> Edge("webhook") >> slack


if __name__ == "__main__":
    print(diagram.export(Path("dist"), display="both").html)
