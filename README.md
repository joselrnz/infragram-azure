# Infragram Azure

Create and edit Azure, Kubernetes and Databricks infrastructure diagrams, import existing estates, review changes and costs, and export Azure Terraform.

One versioned `.infragram.json` document produces an offline HTML editor, SVG, PNG, draw.io and Terraform skeletons. The editor supports nested frames, layers, filtered views, automatic routing, saved layout and custom 3D components. Python authoring, a CLI and an MCP server use the same model.

This edition carries **three vendor libraries**: Azure, Kubernetes and Databricks. It has the same editor and exporter as the full Infragram product, plus `export:azure`, an Azure inventory importer the full product does not have.

[![The Front Door example in the editor: a request's numbered steps lit one by one, from the users through Front Door and App Service to Redis, Azure SQL and Blob storage, then the Steps panel and the Failover flow, and what it costs a month: what costs most lit, the inventory's prices and the Cost tab](docs/images/infragram-tour-azure-front-door.gif)](docs/media/infragram-tour.mp4)

Number a wire with `Edge("HTTPS 443", step=1, says="...")` and it carries its number; click a card and the wires it joins light up, and the Steps panel lists each step's sentence. A second flow, here `Failover`, is drawn with blue squares. An export prices each Azure component from list prices: right-click for what costs most, open **Inventory** for each resource's month, or the **Cost** tab for the total by frame. The [AKS baseline tour](docs/images/infragram-tour-azure-aks.gif) shows lenses, zoom and the dark theme. [Watch both (MP4)](docs/media/infragram-tour.mp4).

## What ships

| Library | Components | Frames |
|---|---:|---:|
| Azure | 715 | 11 |
| Kubernetes | 34 | 4 |
| Databricks | 78 | 4 |
| Shared primitives and core frames | 370 | 21 |

There are 827 vendor icons, 40 frames and four Azure starter templates. Counts are generated in [inventory.md](skills/infragram-azure/references/inventory.md). Shared primitives cover users, servers, databases, networks and common products for the estate around the cloud.

- **Build and edit:** Python diagrams, reusable patterns, project documents and an offline HTML editor.
- **Import:** Azure inventory, Kubernetes clusters, Terraform configuration/plan/state, draw.io, Mermaid, PlantUML, Excalidraw and Visio.
- **Review:** named and filtered views, visual diffs, Terraform plan actions and drift, policy checks and saved layout.
- **Estimate:** approximate Azure monthly list-price costs, itemized by frame and resource, with optional Infracost input.
- **Export:** HTML, SVG, PNG, draw.io, and Azure Terraform as plain resources or Azure Verified Modules.
- **Automate:** the same workflows through CLI commands, MCP tools and plugin hooks.

Terraform output is a skeleton with explicit variables and omissions to review. The tools validate and plan without automatically applying infrastructure. Cost estimates use stated or clearly marked assumed quantities; they do not represent an Azure bill or negotiated discounts.

## Start from a template

```powershell
uv tool install .
infragram-azure new --template azure-hub-spoke-landing-zone
infragram-azure export:project azure-hub-spoke-landing-zone.infragram.json --formats template,html,svg --renderer static
```

Open the exported HTML directly from disk to edit it. The SVG and PNG carry the diagram's title and description above the drawing (`--no-title` leaves them off; see [export](skills/infragram-azure/references/export.md)). Add `png` after installing the optional browser dependencies:

```powershell
uv tool install ".[png]"
playwright install chromium
```

The distribution, the command and the MCP server are all called `infragram-azure`, so this edition installs beside the full product's `infragram` without either replacing the other. The Python import name stays `infragram` in both, so a single Python environment (a virtualenv, not `uv tool` or `pipx`, which give each tool its own) holds one edition at a time.

## Compose as Python

```python
from infragram.author import Diagram, Edge
from infragram.nodes import infragram as shared
from infragram.nodes.azure import compute, networking
from infragram.nodes.frames import azure as az

with Diagram("Azure web service", slug="azure-web-service"):
    users = shared.identity.PublicUsers("Users")
    with az.Subscription("Production"), az.ResourceGroup("rg-prod"):
        with az.VNet("vnet-prod 10.10.0.0/16"), az.Subnet("app 10.10.1.0/24"):
            gateway = networking.ApplicationGateways("Application Gateway")
            app = compute.VirtualMachine("App", "Standard_B2s").sizing(size="Standard_B2s")
    users >> Edge("HTTPS :443") >> gateway >> Edge("HTTP :8080") >> app
```

`infragram-azure compose diagram.py` exports the file. Use `infragram-azure find aks` to find component classes. [compose.md](skills/infragram-azure/references/compose.md) explains authoring; [patterns.md](skills/infragram-azure/references/patterns.md) covers reusable patterns and batch generation.

## Read Azure and Kubernetes

```powershell
az login
infragram-azure export:azure --list-subscriptions
infragram-azure export:azure -s "Production" -s "Connectivity" --grouping both --snapshot-out estate.json
infragram-azure export:azure --from-snapshot estate.json --grouping network --formats template,html
infragram-azure discover:kubernetes --context production
```

`export:azure` uses the Azure CLI's session to read Azure Resource Graph across selected subscriptions. Its network view places resources into their actual subnets; its groups view follows resource groups. It keeps peering endpoints in other subscriptions, tells subnet and NIC security attachments apart, and shows NSG, route-table and NAT gateway badges. Unknown resource types keep a generic icon and are listed in the summary. Snapshots can be replayed without credentials.

`discover:azure` reads one subscription into an editable diagram file and a report, and draws network security rules as traffic. Both only read the estate. See [azure-import.md](skills/infragram-azure/references/azure-import.md) and [terraform.md](skills/infragram-azure/references/terraform.md).

## Import, review and export infrastructure

```powershell
infragram-azure import:terraform ./infra --no-export
infragram-azure import:diagram architecture.drawio --formats template,html
infragram-azure diff before.infragram.json after.infragram.json --report-only
infragram-azure costs project.infragram.json --csv monthly-costs.csv
infragram-azure check:policy project.infragram.json --strict
infragram-azure export:project project.infragram.json --formats terraform,terraform-modules
infragram-azure check:terraform project.infragram.json
```

Configuration, plan and state imports produce editable diagrams and a report. Plan imports show create, update, replace, destroy and drift actions. Policy checks review diagram exposure; Terraform folder scanning uses Checkov or Trivy when installed. A passing diagram check is not a complete security assessment.

[export.md](skills/infragram-azure/references/export.md) covers export formats, list-price assumptions and Infracost. Azure is the only provider this edition writes Terraform for.

## Commands

[//]: # (commands:start)

| Command | What it does |
|---|---|
| `new` | start a diagram file from a shipped example (or a document from a template with --template): its own title and slug, ready to compose |
| `templates` | list the shipped template documents: name, title, libraries, elements and connections; new --template starts from one |
| `compose` | run a Python diagram file and export it to HTML, SVG and PNG |
| `classes` | export a class diagram (a Python file using infragram.uml.ClassDiagram, a Mermaid classDiagram or a .classes.json) to SVG, PNG, a page to look at it (HTML), Mermaid, draw.io and JSON |
| `erd` | export an entity-relationship diagram (a Python file using infragram.uml.ERDiagram, a Mermaid erDiagram or an .erd.json) to SVG, PNG, a page to look at it (HTML), Mermaid, draw.io and JSON |
| `sequence` | export a sequence diagram (a Python file using infragram.sequence, a Mermaid sequenceDiagram or a .sequence.json) to SVG, PNG, a page to look at it (HTML), Mermaid, draw.io and JSON |
| `export:project` | render a .infragram.json document to HTML, SVG and PNG |
| `export:azure` | draw live Azure subscriptions or a saved snapshot, with network or resource-group views |
| `export:set` | export a folder of diagram files, one folder per diagram, checked, with the set's README |
| `find` | which class to import for a component: aks, load balancer, vnet; best match first, then the patterns; --library lists a whole library, --libraries the libraries |
| `recipes` | the 3D items drawn by spec: every recipe with its knobs, the families, colours and glyphs; one in detail, or drawn to an SVG with --svg |
| `diff` | what changed between two versions of a diagram, written out and drawn |
| `check:policy` | what a reviewer would stop in a diagram (a database in a public subnet, the internet reaching a database), and Checkov or Trivy on a Terraform folder when installed |
| `views` | list what --view can draw from a diagram: the views it declares, and every frame by level |
| `costs` | what a diagram costs a month, approximately, added up by frame: Azure priced from the shipped tables, --prices live, or an Infracost breakdown; --csv writes it out |
| `layout:save` | keep what was moved in the editor beside a diagram file, so compose draws it where it was left |
| `schema` | the JSON Schema of an .infragram.json document, for an editor's completion |
| `docs` | list the reference documents the skill ships (compose, frames, providers/azure...), print one, or --path to say where it is |
| `check` | check documents and exported pages: structure, real components, the picture itself, nothing remote |
| `check:terraform` | check that a diagram's Terraform works without deploying it: fmt, init and validate offline, then a plan against mocked providers |
| `verify:render` | render a diagram several times, prove the passes identical, and check the picture in both looks |
| `import:terraform` | draw what a Terraform configuration, plan or state declares: an editable diagram file, a report, and the diagram exported |
| `import:diagram` | draw a draw.io, Mermaid, PlantUML, Excalidraw or Visio diagram (or a Markdown page's blocks) as an editable diagram file, a report, and the diagram exported |
| `import:drawio` | import:diagram for a draw.io file: .drawio, .drawio.png, .drawio.svg, every page |
| `import:mermaid` | import:diagram for Mermaid: a .mmd file, or a Markdown page's mermaid blocks |
| `discover:azure` | draw a live Azure estate, read-only through the az CLI |
| `discover:kubernetes` | draw a live Kubernetes cluster, read-only through kubectl |
| `mcp` | serve these commands to an MCP client over stdio, or over HTTP with --http (the plugin's MCP server) |
| `hook:check` | the plugin's check hook: check a diagram an agent just wrote (event JSON on stdin) |
| `plugin:install` | register the plugin this copy carries with Claude Code, Codex or Pi |
| `plugin:path` | print the plugin folder this copy carries |

The maintainer commands need a checkout of the repository; `infragram --help` lists them, and [Development and scope](#development-and-scope) says which to run when.

[//]: # (commands:end)

`infragram-azure mcp` serves these workflows over stdio. It includes `export_azure` for multi-subscription inventory and snapshot replay, alongside import, diff, costs, checks and normal exports.

## Install the agent plugin

From GitHub, or use a local checkout's path in place of `joselrnz/infragram-azure`.

```text
# Claude Code
claude plugin marketplace add joselrnz/infragram-azure
claude plugin install infragram-azure@infragram-azure

# Codex
codex plugin marketplace add joselrnz/infragram-azure
codex plugin add infragram-azure@infragram-azure

# Pi
pi install git:https://github.com/joselrnz/infragram-azure
```

### Claude Desktop, GitHub Copilot, Cursor and other MCP clients

They use two pieces: the MCP server, whose tools draw, check, price and
export, and the skill. The server needs [uv](https://docs.astral.sh/uv/).
Every example starts it from this source, with the `png` extra so it can
draw PNGs:

```text
infragram-azure[png] @ git+https://github.com/joselrnz/infragram-azure
```

A PNG also needs Chromium, downloaded once:
`uvx --from "infragram-azure[png] @ git+https://github.com/joselrnz/infragram-azure" playwright install chromium`.
Without it the server still writes the HTML and SVG.

**The work folder.** Relative paths in a tool call are read against the
server's work folder, and every answer names files by their absolute path;
absolute paths work too. The work folder is `--workdir PATH` on the server's
command line, else the `INFRAGRAM_WORKDIR` environment variable, else the
folder the client started the server in, which for an editor is the project
it opened. The server records what it writes in your cache folder (one
record per work folder, never inside it), so sending a fixed diagram again
replaces its own file without `force`; a file someone else wrote, or one
edited since, is replaced only with `force`.

**Claude Desktop** starts a server in a folder of its own choosing, so give
the server a work folder. Open Settings, Developer, Edit Config (the file is
`%APPDATA%\Claude\claude_desktop_config.json` on Windows,
`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

```json
{
  "mcpServers": {
    "infragram-azure": {
      "command": "uvx",
      "args": [
        "--from", "infragram-azure[png] @ git+https://github.com/joselrnz/infragram-azure",
        "infragram-azure", "mcp",
        "--workdir", "C:\Users\<you>\Documents\Infragram Azure"
      ]
    }
  }
}
```

On macOS the work folder is a path such as `/Users/<you>/Documents/Infragram Azure`,
and `command` is uvx's full path (`which uvx` prints it), because Claude
Desktop does not read your shell's `PATH`. The folder is made when it is
missing. Restart Claude Desktop, then ask it to draw something: the files land
in that folder. Claude Desktop has no skills folder, so the server's own
instructions and its `infragram://references/...` resources are the guide.

```text
# GitHub Copilot in VS Code: the server in your profile
code --add-mcp '{"name":"infragram-azure","command":"uvx","args":["--from","infragram-azure[png] @ git+https://github.com/joselrnz/infragram-azure","infragram-azure","mcp"]}'
# then copy skills/infragram-azure into the project's .github/skills/

# Cursor: in .cursor/mcp.json (or ~/.cursor/mcp.json)
{"mcpServers": {"infragram-azure": {"command": "uvx", "args": ["--from", "infragram-azure[png] @ git+https://github.com/joselrnz/infragram-azure", "infragram-azure", "mcp"]}}}
# then copy skills/infragram-azure into .cursor/skills/

# Codex: the plugin above is enough; for the MCP tools too
codex mcp add infragram-azure -- uvx --from "infragram-azure[png] @ git+https://github.com/joselrnz/infragram-azure" infragram-azure mcp
```

In VS Code the server can also go in a project's `.vscode/mcp.json` as
`{"servers": {"infragram-azure": {...}}}`. A skill copied out on its own runs
through the package installed once:
`uv tool install "infragram-azure[png] @ git+https://github.com/joselrnz/infragram-azure"`.
The server and its command are `infragram-azure`, so the full Infragram
product's `infragram` server can be installed beside it.

### ChatGPT and other remote clients

ChatGPT cannot start a program on your computer: it only connects to an MCP
server at a public HTTPS URL, added as a custom connector once developer mode
is on in its settings. The server speaks Streamable HTTP when asked:

```bash
uvx --from "infragram-azure[png] @ git+https://github.com/joselrnz/infragram-azure" infragram-azure mcp --http --workdir ~/InfragramAzure
```

It listens on `http://127.0.0.1:8765/mcp` (`--port` changes the port), which
only this computer can reach. ChatGPT needs a tunnel in front of it that gives
a public HTTPS address (for example `cloudflared tunnel --url http://127.0.0.1:8765`
or `ngrok http 8765`), and the tunnel's URL ending in `/mcp`.

**What that exposes.** The tools write files in the work folder (and at any
absolute path the caller names), run diagram files as Python, and `discover`
and `export_azure` read your Azure subscriptions with the credentials you are
signed in with. Whoever can reach the URL can do all of that as you.
ChatGPT's connectors sign in with OAuth or not at all; they cannot send a
fixed token, and this server does not implement OAuth, so through a tunnel it
is open to anyone who learns the URL. Use a work folder holding nothing else,
run the tunnel only while you use it, and stop both afterwards; do not run it
on a machine whose Azure access or files you would not hand to a stranger.

**Listening beyond this computer.** A `--host` other than `127.0.0.1` is
refused unless `INFRAGRAM_MCP_TOKEN` is set, and every request must then carry
`Authorization: Bearer <token>` (a token set on a localhost server is required
the same way). Requests from a web page on another site are refused by their
`Origin`. The server answers each POSTed message in the response and keeps no
session.

Once installed, the plugin adds these commands: `compose`, `export-project`, `export-azure`, `import`, `discover`, `check` and `check-terraform` (in Claude Code, `/infragram-azure:compose` and so on). A hook checks each diagram an agent writes, and the `diagram-reviewer` agent reviews a finished one.

The skill is [SKILL.md](skills/infragram-azure/SKILL.md). The standalone checker is standard-library Python; the package needs Python 3.11+ and pydantic. Browser rendering uses Playwright and Chromium.

## Development and scope

```powershell
uv sync --extra test
python -m pytest tests/unit tests/skill
infragram verify:all
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for repository layout and development gates, and [scope.md](docs/architecture/scope.md) for the supported workflows. The Azure edition keeps its three vendor packs; other vendors' artwork remains in the full product. General editorial diagramming and automatic deployment are outside this edition's scope.

## Provenance and licenses

The code is [MIT licensed](LICENSE). Vendor artwork keeps its source, terms and hashes in each pack's catalog; see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). Azure artwork follows Microsoft's architecture-icon terms, Kubernetes artwork follows its upstream and trademark terms, and the Databricks pack includes its MIT notice and applicable trademark terms. This edition carries no `vendor-unverified` packs.
